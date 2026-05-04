"""Pipeline runner wrapper for GUI integration."""

from __future__ import annotations

import json
import logging
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any, TypedDict

logger = logging.getLogger(__name__)

SKILLS_DIR = Path(__file__).resolve().parent.parent
DEFAULT_SHRINK_PX: int = 30

CONFIG_DIR = Path.home() / ".fluorscope"
CONFIG_FILE = CONFIG_DIR / "config.json"


def load_config() -> dict[str, Any]:
    """Load persisted GUI configuration (last path, etc.)."""
    if not CONFIG_FILE.exists():
        return {}
    try:
        return json.loads(CONFIG_FILE.read_text())
    except (json.JSONDecodeError, OSError):
        return {}


def save_config(config: dict[str, Any]) -> None:
    """Persist GUI configuration to disk (best effort)."""
    try:
        CONFIG_DIR.mkdir(parents=True, exist_ok=True)
        CONFIG_FILE.write_text(json.dumps(config, indent=2))
    except OSError:
        logger.warning("Could not write config to %s", CONFIG_FILE)


def generate_multi_droplet_charts(
    multi_results: dict[str, dict[str, Any]],
    output_dir: Path,
) -> list[Path]:
    """Render AD-vs-HC mean intensity time-series charts for each method.

    Returns the list of generated PNG file paths.
    """
    if not multi_results:
        return []

    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    ad_samples: list[dict[str, Any]] = []
    hc_samples: list[dict[str, Any]] = []
    for name, data in multi_results.items():
        upper = name.upper()
        if upper.startswith("AD"):
            ad_samples.append(data)
        elif upper.startswith("HC"):
            hc_samples.append(data)

    if not ad_samples and not hc_samples:
        return []

    methods = (
        ("method1", "avg_mean", "Avg Mean Intensity"),
        ("method2", "avg_corrected", "Background-Corrected Mean"),
        ("method3", "avg_ratio", "Sample / Background Ratio"),
    )

    output_dir.mkdir(parents=True, exist_ok=True)
    generated: list[Path] = []

    import openpyxl

    wb = openpyxl.Workbook()
    wb.remove(wb.active)

    sheet_names = {
        "method1": "Method1_AvgMean",
        "method2": "Method2_BGCorrected",
        "method3": "Method3_Ratio",
    }

    for method_key, value_key, title in methods:
        fig, ax = plt.subplots(figsize=(10, 6))

        ad_xs, ad_ys = _aggregate_group(ad_samples, method_key, value_key)
        hc_xs, hc_ys = _aggregate_group(hc_samples, method_key, value_key)

        if ad_xs:
            ax.plot(
                ad_xs, ad_ys, marker="o", color="#ef4444",
                linewidth=2, label=f"AD (n={len(ad_samples)})",
            )
        if hc_xs:
            ax.plot(
                hc_xs, hc_ys, marker="s", color="#4a90d9",
                linewidth=2, label=f"HC (n={len(hc_samples)})",
            )

        ax.set_title(title, fontsize=14, fontweight="bold")
        ax.set_xlabel("Time (seconds)")
        ax.set_ylabel(value_key)
        ax.grid(True, alpha=0.3)
        ax.legend(loc="best")
        fig.tight_layout()

        out_path = output_dir / f"multi_{method_key}_AD_vs_HC.png"
        fig.savefig(out_path, dpi=110)
        plt.close(fig)
        generated.append(out_path)

        # --- Export Excel: per-sample values at each timepoint ---
        _export_multi_xlsx(ad_samples, hc_samples, method_key, value_key,
                           wb, sheet_names[method_key])

    xlsx_path = output_dir / "data_multi_droplet.xlsx"
    wb.save(str(xlsx_path))

    return generated


def _export_multi_xlsx(
    ad_samples: list[dict[str, Any]],
    hc_samples: list[dict[str, Any]],
    method_key: str,
    value_key: str,
    wb,
    sheet_name: str,
) -> None:
    """Export multi-droplet chart data to a sheet in the workbook."""
    # Collect all timepoints and per-sample values
    timepoints: dict[float, str] = {}  # secs -> label
    ad_values: dict[str, dict[float, float]] = {}  # sample_name -> {secs: value}
    hc_values: dict[str, dict[float, float]] = {}

    for samples, store in [(ad_samples, ad_values), (hc_samples, hc_values)]:
        for sample in samples:
            name = sample.get("sample", "?")
            store[name] = {}
            for tp in sample.get("timepoints", []):
                secs = tp.get("timepoint_seconds")
                if secs is None or secs <= 0:
                    continue
                value = tp.get(method_key, {}).get(value_key)
                if value is not None:
                    store[name][float(secs)] = float(value)
                    timepoints[float(secs)] = tp.get("timepoint_label", str(secs))

    sorted_secs = sorted(timepoints.keys())
    ad_names = sorted(ad_values.keys())
    hc_names = sorted(hc_values.keys())

    headers = ["Time(sec)", "Time_Label"]
    for n in ad_names:
        headers.append(f"AD_{n}")
    headers.append("AD_Mean")
    for n in hc_names:
        headers.append(f"HC_{n}")
    headers.append("HC_Mean")

    rows = []
    for secs in sorted_secs:
        row: list = [secs, timepoints[secs]]
        ad_vals = []
        for n in ad_names:
            v = ad_values[n].get(secs)
            row.append(round(v, 2) if v is not None else "")
            if v is not None:
                ad_vals.append(v)
        row.append(round(sum(ad_vals) / len(ad_vals), 2) if ad_vals else "")
        hc_vals = []
        for n in hc_names:
            v = hc_values[n].get(secs)
            row.append(round(v, 2) if v is not None else "")
            if v is not None:
                hc_vals.append(v)
        row.append(round(sum(hc_vals) / len(hc_vals), 2) if hc_vals else "")
        rows.append(row)

    ws = wb.create_sheet(title=sheet_name)
    for c, h in enumerate(headers, 1):
        ws.cell(1, c, h)
    for r, row_data in enumerate(rows, 2):
        for c, val in enumerate(row_data, 1):
            ws.cell(r, c, val)


def _aggregate_group(
    samples: list[dict[str, Any]],
    method_key: str,
    value_key: str,
) -> tuple[list[float], list[float]]:
    """Aggregate (timepoint -> mean value) across samples in a group.

    Filters out timepoints with non-positive seconds (e.g. terminal '全干').
    """
    bucket: dict[float, list[float]] = {}
    for sample in samples:
        for tp in sample.get("timepoints", []):
            secs = tp.get("timepoint_seconds")
            if secs is None or secs <= 0:
                continue
            value = tp.get(method_key, {}).get(value_key)
            if value is None:
                continue
            bucket.setdefault(float(secs), []).append(float(value))

    if not bucket:
        return [], []

    sorted_secs = sorted(bucket.keys())
    means = [sum(bucket[s]) / len(bucket[s]) for s in sorted_secs]
    return sorted_secs, means


class FileInfo(TypedDict):
    """Typed structure returned by ``find_files``."""

    nd2: list[Path]
    tif: list[Path]
    json: list[Path]
    png: list[Path]
    results_dir: Path


@dataclass(frozen=True)
class RunResult:
    """Immutable result of a pipeline or analysis run."""

    success: bool
    message: str
    results_dir: Path | None = None
    analyzed_count: int = 0
    failed_count: int = 0


def _ensure_import_path() -> None:
    """Add the skills directory to sys.path so we can import analysis modules."""
    skills_str = str(SKILLS_DIR)
    if skills_str not in sys.path:
        sys.path.insert(0, skills_str)


def find_files(input_dir: Path) -> FileInfo:
    """Scan directory for ND2, TIF, and existing result files."""
    nd2_files = sorted(input_dir.rglob("*.nd2"))

    tif_files = sorted(input_dir.rglob("*.ome.tif"))
    if not tif_files:
        tif_files = sorted(input_dir.rglob("*.tif"))

    # Check common output locations for existing results
    results_dir = _find_results_dir(input_dir)
    json_files = (
        sorted(results_dir.glob("*_stats.json")) if results_dir.exists() else []
    )
    png_files = (
        sorted(results_dir.glob("*_analysis.png")) if results_dir.exists() else []
    )

    return FileInfo(
        nd2=nd2_files,
        tif=tif_files,
        json=json_files,
        png=png_files,
        results_dir=results_dir,
    )


def _find_results_dir(input_dir: Path) -> Path:
    """Locate the results directory, checking common locations."""
    candidates = [
        input_dir / "output" / "results",
        input_dir / "results",
        input_dir,
    ]
    for candidate in candidates:
        if candidate.exists() and (
            list(candidate.glob("*_stats.json"))
            or list(candidate.glob("*_multi_stats.json"))
        ):
            return candidate
    return input_dir / "output" / "results"


def load_results(results_dir: Path) -> dict[str, dict[str, Any]]:
    """Load all JSON result files from the results directory."""
    results: dict[str, dict[str, Any]] = {}
    if not results_dir.exists():
        return results

    for json_file in sorted(results_dir.glob("*_stats.json")):
        # Skip multi-droplet results
        if "_multi_stats.json" in json_file.name:
            continue
        try:
            data = json.loads(json_file.read_text())
            stem = json_file.stem.replace("_stats", "")
            results[stem] = data
        except (json.JSONDecodeError, OSError):
            continue

    return results


def load_multi_results(results_dir: Path) -> dict[str, dict[str, Any]]:
    """Load multi-droplet analysis results."""
    results: dict[str, dict[str, Any]] = {}
    if not results_dir.exists():
        return results

    for json_file in sorted(results_dir.glob("*_multi_stats.json")):
        try:
            data = json.loads(json_file.read_text())
            stem = json_file.stem.replace("_multi_stats", "")
            results[stem] = data
        except (json.JSONDecodeError, OSError):
            continue

    return results


def load_failed(results_dir: Path) -> set[str]:
    """Load names of samples that failed analysis."""
    failed: set[str] = set()
    if not results_dir.exists():
        return failed

    for json_file in sorted(results_dir.glob("*_FAILED.json")):
        stem = json_file.stem.replace("_FAILED", "").replace("_multi", "")
        failed.add(stem)

    return failed


def run_full_pipeline(input_dir: Path) -> RunResult:
    """Run the full ND2 -> TIFF -> Analysis pipeline."""
    _ensure_import_path()

    output_dir = input_dir / "output"

    try:
        from pipeline import run_pipeline as _run_pipeline

        _run_pipeline(
            nd2_dir=input_dir,
            output_dir=output_dir,
            shrink_px=DEFAULT_SHRINK_PX,
            keep_tif=True,
        )

        results_dir = output_dir / "results"
        analyzed = (
            len(list(results_dir.glob("*_stats.json")))
            if results_dir.exists()
            else 0
        )
        failed = (
            len(list(results_dir.glob("*_FAILED.json")))
            if results_dir.exists()
            else 0
        )

        return RunResult(
            success=True,
            message=f"Pipeline complete: {analyzed} analyzed, {failed} failed",
            results_dir=results_dir,
            analyzed_count=analyzed,
            failed_count=failed,
        )
    except (ImportError, RuntimeError, OSError) as exc:
        logger.exception("Pipeline failed")
        return RunResult(success=False, message=f"Pipeline error: {exc}")
    except Exception as exc:
        logger.exception("Pipeline failed with unexpected error")
        return RunResult(
            success=False,
            message=f"Pipeline error: {type(exc).__name__}: {exc}",
        )


def run_analysis_only(tif_dir: Path, output_dir: Path) -> RunResult:
    """Run fluorescence analysis on existing TIF files."""
    _ensure_import_path()

    try:
        from run_all import analyze_all

        analyze_all(
            tif_dir=tif_dir,
            output_dir=output_dir,
            shrink_px=DEFAULT_SHRINK_PX,
        )

        analyzed = len(list(output_dir.glob("*_stats.json")))
        failed = len(list(output_dir.glob("*_FAILED.json")))

        return RunResult(
            success=True,
            message=f"Analysis complete: {analyzed} analyzed, {failed} failed",
            results_dir=output_dir,
            analyzed_count=analyzed,
            failed_count=failed,
        )
    except (ImportError, RuntimeError, OSError) as exc:
        logger.exception("Analysis failed")
        return RunResult(success=False, message=f"Analysis error: {exc}")
    except Exception as exc:
        logger.exception("Analysis failed with unexpected error")
        return RunResult(
            success=False,
            message=f"Analysis error: {type(exc).__name__}: {exc}",
        )


def run_multi_droplet_analysis(input_dir: Path) -> RunResult:
    """Run multi-droplet analysis on directories containing BF.tif."""
    _ensure_import_path()

    try:
        from analyze_multi_droplet import analyze_multi_droplet

        # Find subdirectories with BF.tif
        sample_dirs = []
        # Check if the input_dir itself has BF.tif
        if (input_dir / "BF.tif").exists():
            sample_dirs.append(input_dir)
        # Check subdirectories
        for d in sorted(input_dir.iterdir()):
            if d.is_dir() and (d / "BF.tif").exists():
                sample_dirs.append(d)

        if not sample_dirs:
            return RunResult(
                success=False,
                message="No directories with BF.tif found for multi-droplet analysis",
            )

        results_dir = input_dir / "output" / "results"
        results_dir.mkdir(parents=True, exist_ok=True)

        analyzed = 0
        failed = 0

        for sample_dir in sample_dirs:
            result = analyze_multi_droplet(
                str(sample_dir),
                output_dir=str(results_dir),
            )
            if result is not None:
                analyzed += 1
            else:
                failed += 1

        return RunResult(
            success=analyzed > 0,
            message=f"Multi-droplet: {analyzed} analyzed, {failed} failed",
            results_dir=results_dir,
            analyzed_count=analyzed,
            failed_count=failed,
        )
    except (ImportError, RuntimeError, OSError) as exc:
        logger.exception("Multi-droplet analysis failed")
        return RunResult(
            success=False,
            message=f"Multi-droplet error: {exc}",
        )
    except Exception as exc:
        logger.exception("Multi-droplet analysis failed with unexpected error")
        return RunResult(
            success=False,
            message=f"Multi-droplet error: {type(exc).__name__}: {exc}",
        )
