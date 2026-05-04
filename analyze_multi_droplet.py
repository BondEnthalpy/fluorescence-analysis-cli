#!/usr/bin/env python3
"""
Multi-Droplet TIF Analysis Module

Analyzes directories containing separate TIF files:
  - BF.tif: Brightfield image for droplet boundary detection
  - <time>.tif: Fluorescence images at various timepoints (30s, 40s, 4min, etc.)

Detects multiple droplets, measures fluorescence using three methods:
  Method 1: Per-droplet total & mean fluorescence -> average across all droplets
  Method 2: (Per-droplet mean - background mean) -> average across all droplets
  Method 3: (Per-droplet mean / background mean) ratio -> average across all droplets

Usage:
    python analyze_multi_droplet.py <sample_dir> [--output-dir results]
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import cv2
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import tifffile


# ──────────────────────── Configuration ────────────────────────

MIN_DROPLET_RADIUS = 15      # Minimum pixel radius (ignore small droplets)
MAX_DROPLET_RADIUS = 200     # Maximum pixel radius for a droplet


@dataclass(frozen=True)
class MultiDropletParams:
    """Parameters for multi-droplet detection."""
    min_radius: int = MIN_DROPLET_RADIUS
    max_radius: int = MAX_DROPLET_RADIUS


# ──────────────────────── Timepoint Parsing ────────────────────

def parse_timepoint(filename: str) -> tuple[float, str]:
    """Parse a timepoint filename into seconds and a display label.

    Returns (seconds, label). For non-numeric names like '全干', returns
    (inf, '全干') so they sort last.
    """
    stem = Path(filename).stem

    # Match patterns like '30s', '4min', '2.5min'
    match_sec = re.match(r'^(\d+(?:\.\d+)?)s$', stem, re.IGNORECASE)
    if match_sec:
        secs = float(match_sec.group(1))
        return secs, f"{stem}"

    match_min = re.match(r'^(\d+(?:\.\d+)?)min$', stem, re.IGNORECASE)
    if match_min:
        secs = float(match_min.group(1)) * 60
        return secs, f"{stem}"

    # Special names like '全干' (fully dried)
    return float('inf'), stem


def discover_timepoint_files(sample_dir: Path) -> list[tuple[Path, float, str]]:
    """Discover and sort fluorescence timepoint TIF files in a directory.

    Returns list of (path, seconds, label) sorted by time.
    """
    tif_files = sorted(sample_dir.glob("*.tif"))
    timepoints = []

    for f in tif_files:
        if f.stem.upper() == "BF":
            continue
        if f.name.startswith("."):
            continue
        secs, label = parse_timepoint(f.name)
        timepoints.append((f, secs, label))

    timepoints.sort(key=lambda x: x[1])
    return timepoints


# ──────────────────────── Image Helpers ────────────────────────

def to_grayscale(img: np.ndarray) -> np.ndarray:
    """Convert image to grayscale if needed."""
    if img.ndim == 3 and img.shape[2] == 3:
        return cv2.cvtColor(img, cv2.COLOR_RGB2GRAY)
    if img.ndim == 3 and img.shape[2] == 4:
        return cv2.cvtColor(img, cv2.COLOR_RGBA2GRAY)
    return img


def normalize_to_uint8(img: np.ndarray) -> np.ndarray:
    """Normalize any image to uint8 range."""
    img_f = img.astype(np.float64)
    vmin, vmax = img_f.min(), img_f.max()
    if vmax == vmin:
        return np.zeros_like(img, dtype=np.uint8)
    return ((img_f - vmin) / (vmax - vmin) * 255).astype(np.uint8)


# ──────────────────────── Droplet Detection ───────────────────

def detect_droplets(
    fluor_img: np.ndarray,
    params: MultiDropletParams | None = None,
) -> list[dict[str, Any]]:
    """Detect droplets from a fluorescence image.

    Thresholds the fluorescence image (bright droplets on dark background),
    uses watershed to split touching regions, then keeps regions above the
    minimum size. No shape constraints — droplets can be any shape.

    Args:
        fluor_img: Fluorescence image (RGB or grayscale) — typically the
                   highest-timepoint frame (e.g. 4min.tif).
        params: Detection parameters.

    Returns:
        List of droplet dicts with keys: id, contour, mask, center,
        radius, area, circularity.
    """
    if params is None:
        params = MultiDropletParams()

    gray = to_grayscale(fluor_img)
    h, w = gray.shape
    min_area = np.pi * params.min_radius ** 2
    max_area = np.pi * params.max_radius ** 2

    # Blur to reduce noise
    blurred = cv2.GaussianBlur(gray, (7, 7), 2)

    # OTSU threshold — optimal bright/dark split
    otsu_thr, _ = cv2.threshold(blurred, 0, 255,
                                cv2.THRESH_BINARY + cv2.THRESH_OTSU)

    # Use half the OTSU threshold to capture dimmer droplets too
    low_thr = max(3, int(otsu_thr * 0.5))
    _, binary = cv2.threshold(blurred, low_thr, 255, cv2.THRESH_BINARY)

    # Morphological cleanup
    kernel_small = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (3, 3))
    kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5))
    binary = cv2.morphologyEx(binary, cv2.MORPH_OPEN, kernel_small, iterations=2)
    binary = cv2.morphologyEx(binary, cv2.MORPH_CLOSE, kernel, iterations=2)

    # Watershed to split touching droplets
    dist = cv2.distanceTransform(binary, cv2.DIST_L2, 5)
    dist_uint8 = cv2.normalize(dist, None, 0, 255, cv2.NORM_MINMAX).astype(np.uint8)
    _, sure_fg = cv2.threshold(dist_uint8, 0, 255,
                               cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    sure_fg = sure_fg.astype(np.uint8)

    sure_bg = cv2.dilate(binary, kernel, iterations=3)
    unknown = cv2.subtract(sure_bg, sure_fg)

    n_labels, markers = cv2.connectedComponents(sure_fg)
    markers = markers + 1
    markers[unknown == 255] = 0

    color = cv2.cvtColor(gray, cv2.COLOR_GRAY2BGR)
    markers = cv2.watershed(color, markers)

    # Extract droplets from watershed labels — no shape filtering
    droplets: list[dict[str, Any]] = []
    for label_id in range(2, n_labels + 1):
        region_mask = np.zeros((h, w), dtype=np.uint8)
        region_mask[markers == label_id] = 255

        contours, _ = cv2.findContours(
            region_mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE,
        )
        if not contours:
            continue

        cnt = max(contours, key=cv2.contourArea)
        area = cv2.contourArea(cnt)

        # Only filter by size — ignore small debris, keep everything else
        if area < min_area or area > max_area:
            continue

        perimeter = cv2.arcLength(cnt, True)
        circularity = (
            4 * np.pi * area / (perimeter ** 2) if perimeter > 0 else 0
        )

        (cx, cy), radius = cv2.minEnclosingCircle(cnt)

        # Use the actual contour shape as mask (not a circle)
        mask = np.zeros((h, w), dtype=np.uint8)
        cv2.drawContours(mask, [cnt], -1, 255, -1)

        droplets.append({
            "contour": cnt,
            "mask": mask,
            "center": (int(cx), int(cy)),
            "radius": float(radius),
            "area": float(area),
            "circularity": round(float(circularity), 3),
        })

    # Sort by position (top-to-bottom, left-to-right) and assign IDs
    droplets.sort(key=lambda d: (d["center"][1] // 50, d["center"][0]))
    for i, d in enumerate(droplets):
        d["id"] = i + 1

    return droplets


# ──────────────────── Background Mask ─────────────────────────

def create_background_mask(
    img_shape: tuple[int, ...],
    droplets: list[dict[str, Any]],
) -> np.ndarray:
    """Create a mask of background pixels (not in any droplet)."""
    h, w = img_shape[:2]
    all_mask = np.zeros((h, w), dtype=np.uint8)
    for d in droplets:
        all_mask = cv2.bitwise_or(all_mask, d["mask"])
    bg_mask = cv2.bitwise_not(all_mask)
    return bg_mask


# ──────────────────── Fluorescence Measurement ────────────────

def measure_single_droplet(
    fluor_gray: np.ndarray,
    droplet_mask: np.ndarray,
) -> dict[str, float]:
    """Measure fluorescence within a single droplet mask."""
    pixels = fluor_gray[droplet_mask > 0].astype(np.float64)
    if len(pixels) == 0:
        return {
            "mean": 0.0, "std": 0.0, "median": 0.0,
            "min": 0.0, "max": 0.0,
            "total": 0.0, "pixel_count": 0,
        }
    return {
        "mean": float(np.mean(pixels)),
        "std": float(np.std(pixels)),
        "median": float(np.median(pixels)),
        "min": float(np.min(pixels)),
        "max": float(np.max(pixels)),
        "total": float(np.sum(pixels)),
        "pixel_count": int(len(pixels)),
    }


def measure_fluorescence_multi(
    fluor_img: np.ndarray,
    droplets: list[dict[str, Any]],
    bg_mask: np.ndarray,
) -> dict[str, Any]:
    """Measure fluorescence for all droplets and compute 3-method results.

    Method 1: Per-droplet mean & total -> average across droplets
    Method 2: (Per-droplet mean - bg mean) -> average
    Method 3: (Per-droplet mean / bg mean) -> average ratio
    """
    fluor_gray = to_grayscale(fluor_img).astype(np.float64)

    # Background measurement
    bg_pixels = fluor_gray[bg_mask > 0]
    bg_mean = float(np.mean(bg_pixels)) if len(bg_pixels) > 0 else 0.0
    bg_std = float(np.std(bg_pixels)) if len(bg_pixels) > 0 else 0.0

    # Per-droplet measurements
    per_droplet: list[dict[str, Any]] = []
    for d in droplets:
        m = measure_single_droplet(fluor_gray, d["mask"])
        m["droplet_id"] = d["id"]
        per_droplet.append(m)

    # Method 1: average of per-droplet means and totals
    means = [d["mean"] for d in per_droplet]
    totals = [d["total"] for d in per_droplet]
    method1 = {
        "per_droplet_means": means,
        "per_droplet_totals": totals,
        "avg_mean": float(np.mean(means)) if means else 0.0,
        "avg_total": float(np.mean(totals)) if totals else 0.0,
        "std_mean": float(np.std(means)) if means else 0.0,
    }

    # Method 2: (per-droplet mean - bg mean) -> average
    corrected = [d["mean"] - bg_mean for d in per_droplet]
    method2 = {
        "per_droplet_corrected": corrected,
        "avg_corrected": float(np.mean(corrected)) if corrected else 0.0,
        "std_corrected": float(np.std(corrected)) if corrected else 0.0,
    }

    # Method 3: (per-droplet mean / bg mean) ratio
    if bg_mean > 0:
        ratios = [d["mean"] / bg_mean for d in per_droplet]
    else:
        ratios = [0.0 for _ in per_droplet]
    method3 = {
        "per_droplet_ratio": ratios,
        "avg_ratio": float(np.mean(ratios)) if ratios else 0.0,
        "std_ratio": float(np.std(ratios)) if ratios else 0.0,
    }

    return {
        "bg_mean": bg_mean,
        "bg_std": bg_std,
        "per_droplet": per_droplet,
        "method1": method1,
        "method2": method2,
        "method3": method3,
    }


# ──────────────────── Size Distribution ───────────────────────

def compute_size_stats(droplets: list[dict[str, Any]]) -> dict[str, Any]:
    """Compute size distribution statistics for detected droplets."""
    if not droplets:
        return {"count": 0}

    areas = [d["area"] for d in droplets]
    radii = [d["radius"] for d in droplets]
    circularities = [d["circularity"] for d in droplets]

    return {
        "count": len(droplets),
        "area_mean": float(np.mean(areas)),
        "area_std": float(np.std(areas)),
        "area_min": float(np.min(areas)),
        "area_max": float(np.max(areas)),
        "area_median": float(np.median(areas)),
        "radius_mean": float(np.mean(radii)),
        "radius_std": float(np.std(radii)),
        "radius_min": float(np.min(radii)),
        "radius_max": float(np.max(radii)),
        "circularity_mean": float(np.mean(circularities)),
        "circularity_std": float(np.std(circularities)),
        "areas": [float(a) for a in areas],
        "radii": [float(r) for r in radii],
    }


# ──────────────────── Visualization ───────────────────────────

def generate_multi_droplet_visualization(
    bf_img: np.ndarray,
    droplets: list[dict[str, Any]],
    timepoint_results: list[dict[str, Any]],
    timepoint_labels: list[str],
    size_stats: dict[str, Any],
    sample_name: str,
    output_path: Path,
) -> None:
    """Generate a comprehensive visualization for multi-droplet analysis."""
    n_tp = len(timepoint_results)
    n_cols = 3
    # Rows: [BF+detection, size dist, size hist] + [fluor per TP] + [3 method charts]
    n_fluor_rows = max(1, (n_tp + n_cols - 1) // n_cols)
    n_rows = 2 + n_fluor_rows + 1

    fig = plt.figure(figsize=(6 * n_cols, 5 * n_rows))
    fig.suptitle(f"Multi-Droplet Analysis: {sample_name}", fontsize=16, fontweight="bold")

    # Panel 1: Brightfield + detected droplets
    ax_bf = fig.add_subplot(n_rows, n_cols, 1)
    bf_display = bf_img.copy() if bf_img.ndim == 3 else cv2.cvtColor(bf_img, cv2.COLOR_GRAY2BGR)
    colors = plt.cm.Set1(np.linspace(0, 1, max(len(droplets), 1)))
    for i, d in enumerate(droplets):
        color_bgr = tuple(int(c * 255) for c in colors[i % len(colors)][:3])
        cv2.drawContours(bf_display, [d["contour"]], -1, color_bgr, 2)
        cv2.putText(bf_display, str(d["id"]), d["center"],
                    cv2.FONT_HERSHEY_SIMPLEX, 0.7, color_bgr, 2)
    ax_bf.imshow(bf_display if bf_display.ndim == 3 else bf_display, cmap="gray")
    ax_bf.set_title(f"Detected: {len(droplets)} droplets")
    ax_bf.axis("off")

    # Panel 2: Size distribution (scatter)
    ax_size = fig.add_subplot(n_rows, n_cols, 2)
    if droplets:
        ids = [d["id"] for d in droplets]
        areas = [d["area"] for d in droplets]
        ax_size.bar(ids, areas, color="#4a90d9", alpha=0.8, edgecolor="#2563eb")
        ax_size.set_xlabel("Droplet ID")
        ax_size.set_ylabel("Area (px)")
        ax_size.set_title("Droplet Size Distribution")
        ax_size.grid(True, alpha=0.3)
    else:
        ax_size.text(0.5, 0.5, "No droplets", ha="center", va="center")

    # Panel 3: Size histogram
    ax_hist = fig.add_subplot(n_rows, n_cols, 3)
    if droplets:
        radii = [d["radius"] for d in droplets]
        ax_hist.hist(radii, bins=max(5, len(radii) // 2), color="#10b981",
                     alpha=0.8, edgecolor="#059669")
        ax_hist.set_xlabel("Radius (px)")
        ax_hist.set_ylabel("Count")
        ax_hist.set_title("Radius Distribution")
        ax_hist.grid(True, alpha=0.3)
    else:
        ax_hist.text(0.5, 0.5, "No droplets", ha="center", va="center")

    # Panels 4...: Fluorescence images per timepoint (first frame overlay)
    for t_idx in range(n_tp):
        ax = fig.add_subplot(n_rows, n_cols, n_cols + 1 + t_idx)
        tp_data = timepoint_results[t_idx]

        # Create a heatmap overlay showing per-droplet mean
        heat = np.zeros(bf_img.shape[:2], dtype=np.float64)
        for d_idx, d in enumerate(droplets):
            per_d = tp_data["per_droplet"]
            if d_idx < len(per_d):
                heat[d["mask"] > 0] = per_d[d_idx]["mean"]

        ax.imshow(heat, cmap="hot", interpolation="nearest")
        ax.set_title(f"{timepoint_labels[t_idx]} (M1={tp_data['method1']['avg_mean']:.1f})")
        ax.axis("off")

    # Bottom row: 3 method comparison charts
    if n_tp > 0:
        base = n_cols * (2 + n_fluor_rows)

        # Method 1 time series
        ax_m1 = fig.add_subplot(n_rows, n_cols, base + 1)
        m1_vals = [tp["method1"]["avg_mean"] for tp in timepoint_results]
        m1_stds = [tp["method1"]["std_mean"] for tp in timepoint_results]
        x = list(range(n_tp))
        ax_m1.errorbar(x, m1_vals, yerr=m1_stds, fmt="o-", color="#4a90d9",
                       capsize=4, lw=2, label="Avg Mean")
        ax_m1.set_xlabel("Timepoint")
        ax_m1.set_ylabel("Fluorescence")
        ax_m1.set_title("Method 1: Average Mean")
        ax_m1.set_xticks(x)
        ax_m1.set_xticklabels(timepoint_labels, rotation=45, ha="right", fontsize=8)
        ax_m1.grid(True, alpha=0.3)

        # Method 2 time series
        ax_m2 = fig.add_subplot(n_rows, n_cols, base + 2)
        m2_vals = [tp["method2"]["avg_corrected"] for tp in timepoint_results]
        m2_stds = [tp["method2"]["std_corrected"] for tp in timepoint_results]
        ax_m2.errorbar(x, m2_vals, yerr=m2_stds, fmt="s-", color="#10b981",
                       capsize=4, lw=2, label="Avg Corrected")
        ax_m2.set_xlabel("Timepoint")
        ax_m2.set_ylabel("Fluorescence - BG")
        ax_m2.set_title("Method 2: BG-Corrected Mean")
        ax_m2.set_xticks(x)
        ax_m2.set_xticklabels(timepoint_labels, rotation=45, ha="right", fontsize=8)
        ax_m2.grid(True, alpha=0.3)

        # Method 3 time series
        ax_m3 = fig.add_subplot(n_rows, n_cols, base + 3)
        m3_vals = [tp["method3"]["avg_ratio"] for tp in timepoint_results]
        m3_stds = [tp["method3"]["std_ratio"] for tp in timepoint_results]
        ax_m3.errorbar(x, m3_vals, yerr=m3_stds, fmt="^-", color="#ef4444",
                       capsize=4, lw=2, label="Avg Ratio")
        ax_m3.set_xlabel("Timepoint")
        ax_m3.set_ylabel("Fluorescence / BG")
        ax_m3.set_title("Method 3: Signal/BG Ratio")
        ax_m3.set_xticks(x)
        ax_m3.set_xticklabels(timepoint_labels, rotation=45, ha="right", fontsize=8)
        ax_m3.grid(True, alpha=0.3)

    plt.tight_layout()
    plt.savefig(output_path, dpi=150, bbox_inches="tight")
    plt.close(fig)


# ──────────────────── Main Analysis ───────────────────────────

def analyze_multi_droplet(
    sample_dir: str,
    output_dir: str | None = None,
    params: MultiDropletParams | None = None,
) -> dict[str, Any] | None:
    """Analyze a multi-droplet sample directory.

    Args:
        sample_dir: Path to directory with BF.tif and timepoint TIFs.
        output_dir: Output directory for results.
        params: Detection parameters.

    Returns:
        Result dict, or None on failure.
    """
    sample_dir = Path(sample_dir)
    if not sample_dir.is_dir():
        print(f"Error: Not a directory: {sample_dir}", file=sys.stderr)
        return None

    out = Path(output_dir) if output_dir else sample_dir / "results"
    out.mkdir(parents=True, exist_ok=True)
    sample_name = sample_dir.name

    print(f"Analyzing multi-droplet: {sample_name}")

    # Find BF image (for visualization only)
    bf_path = sample_dir / "BF.tif"
    if not bf_path.exists():
        for f in sample_dir.glob("*.tif"):
            if f.stem.upper() == "BF":
                bf_path = f
                break

    bf_img: np.ndarray | None = None
    if bf_path.exists():
        bf_img = tifffile.imread(str(bf_path))
        print(f"  BF: shape={bf_img.shape}, dtype={bf_img.dtype}")

    # Discover timepoint files
    tp_files = discover_timepoint_files(sample_dir)
    print(f"  Timepoints: {len(tp_files)}")

    if not tp_files:
        print("  Error: No fluorescence timepoint files found", file=sys.stderr)
        return None

    # Find the best fluorescence image for detection: use the latest
    # timepoint (highest time value, excluding '全干' which is inf)
    finite_tp = [(p, s, l) for p, s, l in tp_files if s != float("inf")]
    detect_path = finite_tp[-1][0] if finite_tp else tp_files[-1][0]
    detect_label = finite_tp[-1][2] if finite_tp else tp_files[-1][2]

    detect_img = tifffile.imread(str(detect_path))
    print(f"  Detection source: {detect_label} ({detect_path.name})")

    # Detect droplets from the fluorescence image
    if params is None:
        params = MultiDropletParams()

    droplets = detect_droplets(detect_img, params)
    n_droplets = len(droplets)
    print(f"  Detected {n_droplets} droplets")

    if n_droplets == 0:
        fail_result = {
            "sample": sample_name,
            "status": "failed",
            "error": "No droplets detected",
        }
        fail_path = out / f"{sample_name}_multi_FAILED.json"
        with open(fail_path, "w") as f:
            json.dump(fail_result, f, indent=2)
        return None

    # Size statistics
    size_stats = compute_size_stats(droplets)
    print(f"  Size: mean_area={size_stats['area_mean']:.0f}, "
          f"mean_radius={size_stats['radius_mean']:.1f}")

    # Use the detection image for shapes; fall back to BF if available
    ref_img = bf_img if bf_img is not None else detect_img

    # Background mask
    bg_mask = create_background_mask(ref_img.shape, droplets)

    if not tp_files:
        print("  Error: No fluorescence timepoint files found", file=sys.stderr)
        return None

    # Measure fluorescence at each timepoint
    timepoint_results: list[dict[str, Any]] = []
    timepoint_labels: list[str] = []

    for tp_path, tp_secs, tp_label in tp_files:
        fluor_img = tifffile.imread(str(tp_path))
        measurement = measure_fluorescence_multi(fluor_img, droplets, bg_mask)
        measurement["timepoint_label"] = tp_label
        measurement["timepoint_seconds"] = tp_secs if tp_secs != float("inf") else -1
        timepoint_results.append(measurement)
        timepoint_labels.append(tp_label)

        m1 = measurement["method1"]["avg_mean"]
        m2 = measurement["method2"]["avg_corrected"]
        m3 = measurement["method3"]["avg_ratio"]
        print(f"    {tp_label}: M1={m1:.1f}, M2={m2:.1f}, M3={m3:.2f}")

    # Generate visualization
    vis_path = out / f"{sample_name}_multi_analysis.png"
    generate_multi_droplet_visualization(
        ref_img, droplets, timepoint_results, timepoint_labels,
        size_stats, sample_name, vis_path,
    )
    print(f"  Visualization: {vis_path}")

    # Build result (excluding non-serializable numpy arrays)
    droplet_info = []
    for d in droplets:
        droplet_info.append({
            "id": d["id"],
            "center": d["center"],
            "radius": d["radius"],
            "area": d["area"],
            "circularity": d["circularity"],
        })

    # Clean timepoint results for JSON (remove per_droplet raw data overhead)
    tp_json: list[dict[str, Any]] = []
    for tp in timepoint_results:
        tp_clean: dict[str, Any] = {
            "timepoint_label": tp["timepoint_label"],
            "timepoint_seconds": tp["timepoint_seconds"],
            "bg_mean": tp["bg_mean"],
            "bg_std": tp["bg_std"],
            "method1": tp["method1"],
            "method2": tp["method2"],
            "method3": tp["method3"],
            "per_droplet": [
                {
                    "droplet_id": pd["droplet_id"],
                    "mean": pd["mean"],
                    "std": pd["std"],
                    "total": pd["total"],
                    "pixel_count": pd["pixel_count"],
                }
                for pd in tp["per_droplet"]
            ],
        }
        tp_json.append(tp_clean)

    result: dict[str, Any] = {
        "sample": sample_name,
        "status": "ok",
        "analysis_type": "multi_droplet",
        "image_shape": list(ref_img.shape),
        "n_droplets": n_droplets,
        "droplets": droplet_info,
        "size_stats": size_stats,
        "n_timepoints": len(tp_files),
        "timepoints": tp_json,
    }

    # Save JSON
    json_path = out / f"{sample_name}_multi_stats.json"
    with open(json_path, "w") as f:
        json.dump(result, f, indent=2, default=str)
    print(f"  JSON: {json_path}")

    return result


# ──────────────────── CLI ─────────────────────────────────────

def main() -> None:
    parser = argparse.ArgumentParser(
        description="Multi-droplet fluorescence analysis",
    )
    parser.add_argument("sample_dir", help="Directory with BF.tif and timepoint TIFs")
    parser.add_argument("--output-dir", default=None,
                        help="Output directory (default: <sample_dir>/results)")
    parser.add_argument("--min-radius", type=int, default=MIN_DROPLET_RADIUS,
                        help=f"Min droplet radius in pixels (default: {MIN_DROPLET_RADIUS})")
    parser.add_argument("--max-radius", type=int, default=MAX_DROPLET_RADIUS,
                        help=f"Max droplet radius in pixels (default: {MAX_DROPLET_RADIUS})")

    args = parser.parse_args()

    params = MultiDropletParams(
        min_radius=args.min_radius,
        max_radius=args.max_radius,
    )

    result = analyze_multi_droplet(
        args.sample_dir,
        output_dir=args.output_dir,
        params=params,
    )

    if result is None:
        sys.exit(1)

    print(f"\nDone. {result['n_droplets']} droplets analyzed across "
          f"{result['n_timepoints']} timepoints.")


if __name__ == "__main__":
    main()
