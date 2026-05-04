#!/usr/bin/env python3
"""
TIF Fluorescence Analysis Script

Analyzes a single dual-channel TIF file:
  - Channel 0 (even pages): Fluorescence images
  - Channel 1 (odd pages): Brightfield images for contour detection

Detects droplet boundary via edge detection + flood fill, then measures:
  - Full ROI fluorescence (ROI Mean)
  - Inner ROI (eroded by shrink_px) fluorescence (Inner Mean)
  - Ring region (outer - inner) fluorescence (Ring Mean)
  - Ring-Inner difference = ROI Mean - Inner Mean

All edge detection parameters are exposed for agent-driven tuning.

Usage:
    # Default auto-tune
    python analyze_tif.py <tif_file>

    # Explicit parameters (for agent retry on failed files)
    python analyze_tif.py <tif_file> --blur-k 9 --canny-low 10 --canny-high 50 \
        --dilate-iter 2 --close-k 11 --close-iter 3

    # Adjust area and quality thresholds
    python analyze_tif.py <tif_file> --min-area 0.15 --max-area 0.55 --min-solidity 0.90
"""

from __future__ import annotations

import argparse
import json
import sys
from dataclasses import asdict, dataclass
from pathlib import Path

import cv2
import matplotlib.pyplot as plt
import numpy as np
import tifffile

# ──────────────────────── Configuration ────────────────────────

SHRINK_PX = 30
EXPAND_PX = 15  # Pixels to expand boundary outward to capture all fluorescence

# Default auto-tune search space (from least to most aggressive)
BLUR_KERNELS = [9, 15]
CANNY_PAIRS = [(10, 50), (15, 60), (20, 80), (10, 30), (15, 30)]
DILATE_ITERS = [2, 3, 4, 5]
CLOSE_KERNELS = [11, 15, 21, 31, 41, 51, 61]
CLOSE_ITERS = [3, 4, 5, 6]


@dataclass(frozen=True)
class EdgeParams:
    """Edge detection parameters — all knobs an agent can turn."""
    blur_k: int = 9
    canny_low: int = 10
    canny_high: int = 50
    dilate_iter: int = 2
    close_k: int = 11
    close_iter: int = 3
    min_area: float = 0.15
    max_area: float = 0.55
    min_solidity: float = 0.97
    shrink_px: int = SHRINK_PX


# ──────────────────────── Image helpers ────────────────────────

def normalize_to_uint8(img: np.ndarray) -> np.ndarray:
    img_min, img_max = img.min(), img.max()
    if img_max == img_min:
        return np.zeros_like(img, dtype=np.uint8)
    return ((img - img_min) / (img_max - img_min) * 255).astype(np.uint8)


# ──────────────────── Contour detection ────────────────────────

def _detect_with_params(img8: np.ndarray, p: EdgeParams) -> tuple[np.ndarray | None, np.ndarray | None]:
    """Run edge detection + flood fill with a single parameter set."""
    h, w = img8.shape
    blurred = cv2.GaussianBlur(img8, (p.blur_k, p.blur_k), 2)
    edges = cv2.Canny(blurred, p.canny_low, p.canny_high)

    ks = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5))
    proc = cv2.dilate(edges, ks, iterations=p.dilate_iter)
    kc = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (p.close_k, p.close_k))
    proc = cv2.morphologyEx(proc, cv2.MORPH_CLOSE, kc, iterations=p.close_iter)

    filled = proc.copy()
    fm = np.zeros((h + 2, w + 2), np.uint8)
    for pt in [(0, 0), (w - 1, 0), (0, h - 1), (w - 1, h - 1)]:
        cv2.floodFill(filled, fm, pt, 255)
    mask = cv2.bitwise_not(filled)

    mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, ks, iterations=2)
    mask = cv2.morphologyEx(
        mask, cv2.MORPH_CLOSE,
        cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (15, 15)),
        iterations=3,
    )

    contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    if not contours:
        return None, None

    largest = max(contours, key=cv2.contourArea)
    area = cv2.contourArea(largest)
    area_ratio = area / mask.size

    if not (p.min_area < area_ratio < p.max_area):
        return None, None

    # Quality check: solidity = contour area / convex hull area
    hull = cv2.convexHull(largest)
    hull_area = cv2.contourArea(hull)
    solidity = area / hull_area if hull_area > 0 else 0
    if solidity < p.min_solidity:
        return None, None

    clean = np.zeros_like(mask)
    cv2.drawContours(clean, [largest], -1, 255, -1)
    return clean, largest


def detect_boundary_explicit(brightfield_img: np.ndarray, params: EdgeParams) -> tuple[np.ndarray | None, np.ndarray | None, dict]:
    """Detect boundary with explicit parameters (no auto-tuning)."""
    img8 = normalize_to_uint8(brightfield_img)
    mask, contour = _detect_with_params(img8, params)
    info = {"method": "edge", "params": asdict(params)}
    if mask is not None:
        info["status"] = "ok"
        area_ratio = np.sum(mask > 0) / mask.size
        hull = cv2.convexHull(contour)
        solidity = cv2.contourArea(contour) / cv2.contourArea(hull)
        info["area_ratio"] = round(area_ratio, 4)
        info["solidity"] = round(solidity, 4)
    else:
        info["status"] = "failed"
    return mask, contour, info


def _build_param_combos(min_area: float, max_area: float, min_solidity: float) -> list[EdgeParams]:
    """Generate parameter combos sorted by aggressiveness (least distortion first)."""
    combos = []
    for blur_k in BLUR_KERNELS:
        for canny_low, canny_high in CANNY_PAIRS:
            for dilate_iter in DILATE_ITERS:
                for close_k in CLOSE_KERNELS:
                    for close_iter in CLOSE_ITERS:
                        # Aggressiveness score: large close kernels distort shape more
                        # Prefer more dilation (gap-filling) over larger close (shape-distorting)
                        aggr = close_k * close_iter - dilate_iter * 5
                        combos.append((aggr, EdgeParams(
                            blur_k=blur_k, canny_low=canny_low, canny_high=canny_high,
                            dilate_iter=dilate_iter, close_k=close_k, close_iter=close_iter,
                            min_area=min_area, max_area=max_area, min_solidity=min_solidity,
                        )))
    combos.sort(key=lambda x: x[0])
    return [p for _, p in combos]


def detect_boundary_autotune(brightfield_img: np.ndarray,
                             min_area: float = 0.15, max_area: float = 0.55,
                             min_solidity: float = 0.97) -> tuple[np.ndarray | None, np.ndarray | None, dict]:
    """Auto-tune edge detection parameters, searching least aggressive first."""
    img8 = normalize_to_uint8(brightfield_img)
    combos = _build_param_combos(min_area, max_area, min_solidity)

    for p in combos:
        mask, contour = _detect_with_params(img8, p)
        if mask is not None:
            area_ratio = np.sum(mask > 0) / mask.size
            hull = cv2.convexHull(contour)
            solidity = cv2.contourArea(contour) / cv2.contourArea(hull)
            return mask, contour, {
                "method": "edge", "status": "ok", "params": asdict(p),
                "area_ratio": round(area_ratio, 4), "solidity": round(solidity, 4),
            }

    return None, None, {"method": "edge", "status": "failed",
                        "hint": "Try: --min-solidity 0.93 or --max-area 0.60 or --close-k 31 --close-iter 6"}


# ──────────────────── Boundary expansion ──────────────────────

def expand_mask(mask: np.ndarray, expand_px: int) -> tuple[np.ndarray, np.ndarray | None]:
    """Dilate mask outward by expand_px to capture surrounding fluorescence.

    Returns the expanded mask and the new contour extracted from it.
    """
    if expand_px <= 0:
        contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        contour = max(contours, key=cv2.contourArea) if contours else None
        return mask, contour

    kernel_size = 2 * expand_px + 1
    kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (kernel_size, kernel_size))
    expanded = cv2.dilate(mask, kernel, iterations=1)

    contours, _ = cv2.findContours(expanded, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    contour = max(contours, key=cv2.contourArea) if contours else None
    return expanded, contour


# ──────────────────── Ring mask creation ───────────────────────

def create_ring_masks(mask: np.ndarray, shrink_px: int) -> tuple[np.ndarray, np.ndarray]:
    kernel_size = 2 * shrink_px + 1
    ek = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (kernel_size, kernel_size))
    inner_mask = cv2.erode(mask, ek, iterations=1)
    ring_mask = cv2.subtract(mask, inner_mask)
    return inner_mask, ring_mask


# ──────────────────── Fluorescence measurement ─────────────────

def measure_fluorescence(fluor_img: np.ndarray, mask: np.ndarray,
                         inner_mask: np.ndarray, ring_mask: np.ndarray) -> dict:
    roi_pixels = fluor_img[mask > 0]
    inner_pixels = fluor_img[inner_mask > 0]
    ring_pixels = fluor_img[ring_mask > 0]
    bg_pixels = fluor_img[mask == 0]

    bg_mean = float(np.mean(bg_pixels)) if len(bg_pixels) > 0 else 0.0
    roi_mean = float(np.mean(roi_pixels))
    inner_mean = float(np.mean(inner_pixels)) if len(inner_pixels) > 0 else 0.0
    ring_mean = float(np.mean(ring_pixels)) if len(ring_pixels) > 0 else 0.0

    return {
        "roi_mean": roi_mean,
        "roi_std": float(np.std(roi_pixels)),
        "roi_median": float(np.median(roi_pixels)),
        "roi_min": int(np.min(roi_pixels)),
        "roi_max": int(np.max(roi_pixels)),
        "roi_total": float(np.sum(roi_pixels.astype(np.float64))),
        "roi_pixel_count": int(len(roi_pixels)),
        "inner_mean": inner_mean,
        "inner_pixel_count": int(len(inner_pixels)),
        "ring_mean": ring_mean,
        "ring_pixel_count": int(len(ring_pixels)),
        "ring_minus_inner": max(0.0, roi_mean - inner_mean),
        "bg_mean": bg_mean,
        "bg_std": float(np.std(bg_pixels)) if len(bg_pixels) > 0 else 0.0,
        "corrected_mean": roi_mean - bg_mean,
    }


# ──────────────────── Visualization ────────────────────────────

def generate_visualization(data: np.ndarray, mask: np.ndarray, inner_mask: np.ndarray,
                           ring_mask: np.ndarray, contour, stats_list: list,
                           filename: str, output_path: Path, shrink_px: int) -> None:
    n_timepoints = data.shape[0]
    n_cols = min(4, n_timepoints + 2)
    n_rows = (n_timepoints + 2 + n_cols - 1) // n_cols + 1

    fig = plt.figure(figsize=(5 * n_cols, 5 * n_rows))
    fig.suptitle(f"Fluorescence Analysis: {filename}", fontsize=14, fontweight="bold")

    # Panel 1: Brightfield + contours
    ax_bf = fig.add_subplot(n_rows, n_cols, 1)
    bf_img = normalize_to_uint8(data[0, 1])
    bf_overlay = cv2.cvtColor(bf_img, cv2.COLOR_GRAY2BGR)
    if contour is not None:
        cv2.drawContours(bf_overlay, [contour], -1, (0, 255, 0), 2)
    inner_cts, _ = cv2.findContours(inner_mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    if inner_cts:
        cv2.drawContours(bf_overlay, inner_cts, -1, (0, 255, 255), 2)
    ax_bf.imshow(bf_overlay)
    ax_bf.set_title("BF: green=ROI, yellow=inner")
    ax_bf.axis("off")

    # Panel 2: Ring mask
    ax_ring = fig.add_subplot(n_rows, n_cols, 2)
    ring_vis = np.zeros((*mask.shape, 3), dtype=np.uint8)
    ring_vis[inner_mask > 0] = [80, 80, 80]
    ring_vis[ring_mask > 0] = [0, 200, 0]
    ax_ring.imshow(ring_vis)
    ax_ring.set_title(f"Ring ({shrink_px}px): green=ring, gray=inner")
    ax_ring.axis("off")

    # Fluorescence frames
    for t in range(n_timepoints):
        ax = fig.add_subplot(n_rows, n_cols, 3 + t)
        fluor8 = normalize_to_uint8(data[t, 0])
        overlay = cv2.cvtColor(fluor8, cv2.COLOR_GRAY2BGR)
        if contour is not None:
            cv2.drawContours(overlay, [contour], -1, (0, 255, 0), 2)
        if inner_cts:
            cv2.drawContours(overlay, inner_cts, -1, (0, 255, 255), 2)
        ax.imshow(overlay)
        ax.set_title(f"T={t} ring={stats_list[t]['ring_mean']:.1f}")
        ax.axis("off")

    # Chart
    ax_chart = fig.add_subplot(n_rows, 1, n_rows)
    ts = list(range(n_timepoints))
    ax_chart.plot(ts, [s["roi_mean"] for s in stats_list], "o-", color="green", lw=2, label="Full ROI Mean")
    ax_chart.plot(ts, [s["inner_mean"] for s in stats_list], "s--", color="blue", lw=2, label=f"Inner (-{shrink_px}px) Mean")
    ax_chart.plot(ts, [s["ring_mean"] for s in stats_list], "^-.", color="red", lw=2, label=f"Ring ({shrink_px}px) Mean")
    ax_chart.plot(ts, [s["ring_minus_inner"] for s in stats_list], "D:", color="purple", lw=2, label="ROI - Inner")
    ax_chart.set_xlabel("Timepoint")
    ax_chart.set_ylabel("Fluorescence Intensity")
    ax_chart.set_title("Fluorescence: Full ROI / Inner / Ring / (ROI-Inner)")
    ax_chart.legend()
    ax_chart.set_xticks(ts)
    ax_chart.grid(True, alpha=0.3)

    plt.tight_layout()
    plt.savefig(output_path, dpi=150, bbox_inches="tight")
    plt.close(fig)


# ──────────────────── Main analysis ────────────────────────────

def analyze_tif(tif_path: str, output_dir: str | None = None,
                params: EdgeParams | None = None,
                shrink_px: int = SHRINK_PX,
                expand_px: int = EXPAND_PX,
                min_area: float = 0.15, max_area: float = 0.55,
                min_solidity: float = 0.97) -> dict | None:
    """Analyze a single TIF file.

    Args:
        tif_path: Path to TIF file.
        output_dir: Output directory.
        params: Explicit EdgeParams. If None, auto-tunes.
        shrink_px: Pixels to erode inward for ring analysis.
        expand_px: Pixels to expand boundary outward to capture all fluorescence.
        min_area / max_area / min_solidity: Thresholds for auto-tune mode.

    Returns:
        Result dict, or None on failure.
    """
    tif_path = Path(tif_path)
    if not tif_path.exists():
        print(f"Error: File not found: {tif_path}", file=sys.stderr)
        return None

    out = Path(output_dir) if output_dir else Path("results")
    out.mkdir(parents=True, exist_ok=True)
    stem = tif_path.stem

    print(f"Analyzing: {tif_path.name}")

    data = tifffile.imread(str(tif_path))
    if data.ndim != 4 or data.shape[1] != 2:
        print(f"  Error: Unexpected shape {data.shape}, expected (T, 2, Y, X)", file=sys.stderr)
        return None

    n_tp = data.shape[0]
    print(f"  Shape: {data.shape} ({n_tp} timepoints)")

    # Detect boundary
    brightfield = data[0, 1]
    if params is not None:
        mask, contour, det_info = detect_boundary_explicit(brightfield, params)
    else:
        mask, contour, det_info = detect_boundary_autotune(
            brightfield, min_area=min_area, max_area=max_area, min_solidity=min_solidity)

    if mask is None:
        hint = det_info.get("hint", "")
        print(f"  FAILED: Could not detect boundary. {hint}", file=sys.stderr)
        # Save failure info for agent
        fail_path = out / f"{stem}_FAILED.json"
        with open(fail_path, "w") as f:
            json.dump({"filename": tif_path.name, "detection": det_info}, f, indent=2)
        return None

    area_ratio = det_info["area_ratio"]
    solidity = det_info["solidity"]
    p_used = det_info.get("params", {})
    print(f"  Boundary OK: area={area_ratio:.1%}, solidity={solidity:.3f}, "
          f"params=(blur={p_used.get('blur_k')}, canny={p_used.get('canny_low')}-{p_used.get('canny_high')}, "
          f"dilate={p_used.get('dilate_iter')}, close={p_used.get('close_k')}x{p_used.get('close_iter')})")

    # Expand boundary outward to capture all fluorescence
    if expand_px > 0:
        mask, contour = expand_mask(mask, expand_px)
        expanded_area_ratio = np.sum(mask > 0) / mask.size
        print(f"  Expanded +{expand_px}px: area {area_ratio:.1%} -> {expanded_area_ratio:.1%}")
        area_ratio = expanded_area_ratio

    # Ring masks
    inner_mask, ring_mask = create_ring_masks(mask, shrink_px)
    print(f"  Inner (-{shrink_px}px): {np.sum(inner_mask > 0)} px | Ring: {np.sum(ring_mask > 0)} px")

    # Measure
    stats_list = []
    for t in range(n_tp):
        s = measure_fluorescence(data[t, 0], mask, inner_mask, ring_mask)
        s["timepoint"] = t
        stats_list.append(s)
        print(f"  T={t}: ROI={s['roi_mean']:.1f}, inner={s['inner_mean']:.1f}, "
              f"ring={s['ring_mean']:.1f}, ROI-inner={s['ring_minus_inner']:.1f}")

    # Visualization
    vis_path = out / f"{stem}_analysis.png"
    generate_visualization(data, mask, inner_mask, ring_mask, contour,
                           stats_list, tif_path.name, vis_path, shrink_px)
    print(f"  Visualization: {vis_path}")

    # Save JSON
    result = {
        "filename": tif_path.name,
        "shape": list(data.shape),
        "n_timepoints": n_tp,
        "detection": det_info,
        "expand_px": expand_px,
        "shrink_px": shrink_px,
        "mask_pixels": int(np.sum(mask > 0)),
        "mask_area_ratio": round(area_ratio, 4),
        "inner_pixels": int(np.sum(inner_mask > 0)),
        "ring_pixels": int(np.sum(ring_mask > 0)),
        "timepoints": stats_list,
    }
    json_path = out / f"{stem}_stats.json"
    with open(json_path, "w") as f:
        json.dump(result, f, indent=2)

    return result


# ──────────────────── CLI ──────────────────────────────────────

def main() -> None:
    parser = argparse.ArgumentParser(
        description="Analyze a dual-channel TIF file for fluorescence intensity",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  # Auto-tune (default)
  python analyze_tif.py sample.tif

  # Explicit params (agent retry)
  python analyze_tif.py sample.tif --blur-k 15 --canny-low 15 --canny-high 60

  # Relax constraints for difficult files
  python analyze_tif.py sample.tif --min-solidity 0.85 --max-area 0.60
""")
    parser.add_argument("tif_file", help="Path to the TIF file")
    parser.add_argument("--output-dir", default="results")
    parser.add_argument("--shrink-px", type=int, default=SHRINK_PX,
                        help=f"Pixels to shrink ROI for ring analysis (default: {SHRINK_PX})")
    parser.add_argument("--expand-px", type=int, default=EXPAND_PX,
                        help=f"Pixels to expand boundary outward (default: {EXPAND_PX})")

    # Edge detection params (if ANY is set, use explicit mode; otherwise auto-tune)
    edge = parser.add_argument_group("Edge detection parameters (explicit mode)")
    edge.add_argument("--blur-k", type=int, help="Gaussian blur kernel size (odd, e.g. 9, 15)")
    edge.add_argument("--canny-low", type=int, help="Canny low threshold (e.g. 10, 20)")
    edge.add_argument("--canny-high", type=int, help="Canny high threshold (e.g. 50, 80)")
    edge.add_argument("--dilate-iter", type=int, help="Edge dilation iterations (e.g. 2, 3)")
    edge.add_argument("--close-k", type=int, help="Morphological close kernel (e.g. 11, 21)")
    edge.add_argument("--close-iter", type=int, help="Morphological close iterations (e.g. 3, 5)")

    # Quality thresholds (used in both modes)
    qual = parser.add_argument_group("Quality thresholds")
    qual.add_argument("--min-area", type=float, default=0.15, help="Min ROI area ratio (default: 0.15)")
    qual.add_argument("--max-area", type=float, default=0.55, help="Max ROI area ratio (default: 0.55)")
    qual.add_argument("--min-solidity", type=float, default=0.97,
                      help="Min contour solidity to accept (default: 0.97)")

    args = parser.parse_args()

    # Determine mode: explicit if any edge param is set
    edge_args = {k: getattr(args, k) for k in ["blur_k", "canny_low", "canny_high",
                                                 "dilate_iter", "close_k", "close_iter"]
                 if getattr(args, k) is not None}

    if edge_args:
        # Fill defaults for unset params
        defaults = EdgeParams()
        params = EdgeParams(
            blur_k=edge_args.get("blur_k", defaults.blur_k),
            canny_low=edge_args.get("canny_low", defaults.canny_low),
            canny_high=edge_args.get("canny_high", defaults.canny_high),
            dilate_iter=edge_args.get("dilate_iter", defaults.dilate_iter),
            close_k=edge_args.get("close_k", defaults.close_k),
            close_iter=edge_args.get("close_iter", defaults.close_iter),
            min_area=args.min_area,
            max_area=args.max_area,
            min_solidity=args.min_solidity,
            shrink_px=args.shrink_px,
        )
        print(f"Mode: explicit params {asdict(params)}")
    else:
        params = None
        print("Mode: auto-tune")

    result = analyze_tif(
        args.tif_file, args.output_dir,
        params=params, shrink_px=args.shrink_px, expand_px=args.expand_px,
        min_area=args.min_area, max_area=args.max_area, min_solidity=args.min_solidity,
    )

    if result is None:
        sys.exit(1)
    print(f"\nDone. Results in: {args.output_dir}/")


if __name__ == "__main__":
    main()
