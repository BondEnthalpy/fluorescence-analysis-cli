#!/usr/bin/env python3
"""
Batch Fluorescence Analysis & Report Generation

Runs analyze_tif.py on all TIF files in the tif/ directory,
then generates a consolidated HTML report with comparisons.

Usage:
    python run_all.py [--tif-dir tif] [--output-dir results] [--shrink-px 30]
"""

import argparse
import re
import sys
from datetime import datetime
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.patches import Patch

from analyze_tif import SHRINK_PX, analyze_tif, EdgeParams


def parse_sample_info(filename: str) -> tuple:
    """Extract sample name and position from filename like 'AD3-160-8%AS001_P1.ome.tif'."""
    name = Path(filename).stem.replace(".ome", "")
    match = re.match(r"(AD\d+|HC\d+)", name)
    sample_group = match.group(1) if match else name
    pos_match = re.search(r"_(P\d+)", name)
    position = pos_match.group(1) if pos_match else ""
    return sample_group, position, name


def _split_ad_hc(sample_data: dict) -> tuple:
    ad = {k: v for k, v in sample_data.items() if v["group"].startswith("AD")}
    hc = {k: v for k, v in sample_data.items() if v["group"].startswith("HC")}
    return ad, hc


def generate_comparison_charts(all_results: list, output_dir: Path,
                               shrink_px: int) -> tuple:
    """Generate comparison charts across all samples."""
    from scipy import stats

    sample_data = {}
    for r in all_results:
        group, pos, name = parse_sample_info(r["filename"])
        key = f"{group}_{pos}"
        sample_data[key] = {
            "group": group, "position": pos, "name": name,
            "timepoints": r["timepoints"], "n_timepoints": r["n_timepoints"],
        }

    ad_samples, hc_samples = _split_ad_hc(sample_data)

    import openpyxl

    wb = openpyxl.Workbook()
    wb.remove(wb.active)

    # Chart 1: Ring-Inner Fluorescence bar charts for each timepoint
    max_t = max(info["n_timepoints"] for info in sample_data.values())
    chart2_list = []

    for t in range(max_t):
        fig, ax = plt.subplots(figsize=(10, 6))

        # Collect ring_minus_inner values for each sample at time t
        ad_ring_vals = []
        hc_ring_vals = []
        ad_labels = []
        hc_labels = []

        for key, info in sorted(ad_samples.items()):
            if t < info["n_timepoints"]:
                ad_ring_vals.append(info["timepoints"][t]["ring_minus_inner"])
                # Extract sample number (e.g., AD1, AD3, AD7)
                match = re.match(r'(AD\d+)', info["group"])
                ad_labels.append(match.group(1) if match else info["group"])

        for key, info in sorted(hc_samples.items()):
            if t < info["n_timepoints"]:
                hc_ring_vals.append(info["timepoints"][t]["ring_minus_inner"])
                # Extract sample number (e.g., HC98, HC99, HC100)
                match = re.match(r'(HC\d+)', info["group"])
                hc_labels.append(match.group(1) if match else info["group"])

        # Get unique sample names and their average values
        ad_unique = {}
        for label, val in zip(ad_labels, ad_ring_vals):
            if label not in ad_unique:
                ad_unique[label] = []
            ad_unique[label].append(val)

        hc_unique = {}
        for label, val in zip(hc_labels, hc_ring_vals):
            if label not in hc_unique:
                hc_unique[label] = []
            hc_unique[label].append(val)

        # Prepare bar data
        all_labels = list(ad_unique.keys()) + list(hc_unique.keys())
        ad_means = [np.mean(ad_unique[k]) for k in ad_unique.keys()]
        hc_means = [np.mean(hc_unique[k]) for k in hc_unique.keys()]
        ad_stds = [np.std(ad_unique[k]) for k in ad_unique.keys()]
        hc_stds = [np.std(hc_unique[k]) for k in hc_unique.keys()]

        # Create bars
        x_ad = np.arange(len(ad_unique))
        x_hc = np.arange(len(hc_unique)) + len(ad_unique) + 0.5

        bars_ad = ax.bar(x_ad, ad_means, yerr=ad_stds, color='salmon',
                         edgecolor='gray', capsize=5, width=0.6)
        bars_hc = ax.bar(x_hc, hc_means, yerr=hc_stds, color='skyblue',
                         edgecolor='gray', capsize=5, width=0.6)

        # Add individual P1/P2 points
        for i, (label, vals) in enumerate(ad_unique.items()):
            for j, val in enumerate(vals):
                ax.scatter(i + (j - len(vals)/2 + 0.5) * 0.15, val,
                          color='black', s=40, zorder=5)
                ax.annotate(f'P{j+1}', (i + (j - len(vals)/2 + 0.5) * 0.15, val),
                           textcoords='offset points', xytext=(0, 5),
                           ha='center', fontsize=8)

        for i, (label, vals) in enumerate(hc_unique.items()):
            x_pos = x_hc[i]
            for j, val in enumerate(vals):
                ax.scatter(x_pos + (j - len(vals)/2 + 0.5) * 0.15, val,
                          color='black', s=40, zorder=5)
                ax.annotate(f'P{j+1}', (x_pos + (j - len(vals)/2 + 0.5) * 0.15, val),
                           textcoords='offset points', xytext=(0, 5),
                           ha='center', fontsize=8)

        # Set labels
        ax.set_xticks(list(x_ad) + list(x_hc))
        ax.set_xticklabels(list(ad_unique.keys()) + list(hc_unique.keys()), rotation=45, ha='right')
        ax.set_ylabel(f'Ring-Inner Fluorescence ({shrink_px}px)', fontsize=12)
        ax.set_title(f'Ring-Inner Fluorescence by Sample (T={t})', fontsize=14)
        ax.legend(handles=[Patch(facecolor='salmon', label='AD'),
                          Patch(facecolor='skyblue', label='HC')], fontsize=11)
        ax.grid(True, alpha=0.3, axis='y')

        plt.tight_layout()
        chart_path = output_dir / f"comparison_ring_inner_T{t:02d}.png"
        plt.savefig(chart_path, dpi=150, bbox_inches='tight')
        plt.close(fig)
        chart2_list.append(chart_path)

        # --- Export Excel: per-sample data for this timepoint ---
        xlsx_rows = []
        for label in sorted(ad_unique.keys()):
            vals = ad_unique[label]
            xlsx_rows.append([label, "AD"] + [round(v, 2) for v in vals] + [round(np.mean(vals), 2)])
        for label in sorted(hc_unique.keys()):
            vals = hc_unique[label]
            xlsx_rows.append([label, "HC"] + [round(v, 2) for v in vals] + [round(np.mean(vals), 2)])
        xlsx_headers = ["Sample", "Group"]
        max_p = max(len(v) for v in list(ad_unique.values()) + list(hc_unique.values()))
        for p in range(max_p):
            xlsx_headers.append(f"P{p+1}")
        xlsx_headers.append("Mean")
        _add_sheet(wb, f"RingInner_T{t:02d}", xlsx_headers, xlsx_rows)

    # Chart 3: AD vs HC bar charts (per timepoint, sample = mean of P1/P2)
    bar_chart_paths = generate_ad_hc_bar_charts(sample_data, output_dir, shrink_px, wb=wb)

    # Chart 4: Time series charts with fold change annotations
    generate_time_series_charts(all_results, output_dir, shrink_px, wb=wb)

    xlsx_path = output_dir / "data_single_droplet.xlsx"
    wb.save(str(xlsx_path))

    return bar_chart_paths, chart2_list


def generate_ad_hc_bar_charts(sample_data: dict, output_dir: Path, shrink_px: int,
                              wb=None) -> list:
    """Generate AD vs HC bar charts for each timepoint.

    Each sample's value = mean of its P1 and P2 replicates.
    Bar = group mean (AD or HC), dots = individual sample values.
    """
    ad_samples, hc_samples = _split_ad_hc(sample_data)
    max_t = max(info["n_timepoints"] for info in sample_data.values())
    chart_paths = []

    for t in range(max_t):
        # Compute per-sample mean (average of P1, P2) at timepoint t
        ad_sample_vals = {}
        for key, info in ad_samples.items():
            if t < info["n_timepoints"]:
                group = info["group"]
                val = info["timepoints"][t]["ring_minus_inner"]
                if group not in ad_sample_vals:
                    ad_sample_vals[group] = []
                ad_sample_vals[group].append(val)

        hc_sample_vals = {}
        for key, info in hc_samples.items():
            if t < info["n_timepoints"]:
                group = info["group"]
                val = info["timepoints"][t]["ring_minus_inner"]
                if group not in hc_sample_vals:
                    hc_sample_vals[group] = []
                hc_sample_vals[group].append(val)

        # Each sample = mean of its P replicates
        ad_means = [np.mean(vals) for vals in ad_sample_vals.values()]
        hc_means = [np.mean(vals) for vals in hc_sample_vals.values()]

        ad_group_mean = np.mean(ad_means) if ad_means else 0
        hc_group_mean = np.mean(hc_means) if hc_means else 0
        ad_group_std = np.std(ad_means) if ad_means else 0
        hc_group_std = np.std(hc_means) if hc_means else 0

        fig, ax = plt.subplots(figsize=(8, 7))

        bars = ax.bar([0, 1], [ad_group_mean, hc_group_mean],
                      yerr=[ad_group_std, hc_group_std],
                      color=['salmon', 'skyblue'], edgecolor='gray',
                      capsize=8, width=0.5)

        # Overlay individual sample values as dots
        jitter = 0.08
        for i, vals in enumerate(ad_means):
            x_jitter = np.random.uniform(-jitter, jitter)
            ax.scatter(0 + x_jitter, vals, color='darkred', s=60, zorder=5,
                      edgecolors='white', linewidth=0.5)

        for i, vals in enumerate(hc_means):
            x_jitter = np.random.uniform(-jitter, jitter)
            ax.scatter(1 + x_jitter, vals, color='darkblue', s=60, zorder=5,
                      edgecolors='white', linewidth=0.5)

        ax.set_xticks([0, 1])
        ax.set_xticklabels([f'AD\n(n={len(ad_means)})', f'HC\n(n={len(hc_means)})'])
        ax.set_ylabel(f'Ring-Inner Fluorescence ({shrink_px}px)', fontsize=12)
        ax.set_title(f'AD vs HC: Ring-Inner Fluorescence (T={t})', fontsize=14)
        ax.grid(True, alpha=0.3, axis='y')

        plt.tight_layout()
        chart_path = output_dir / f"comparison_AD_HC_bar_T{t:02d}.png"
        plt.savefig(chart_path, dpi=150, bbox_inches='tight')
        plt.close(fig)
        chart_paths.append(chart_path)

        # --- Export Excel: AD and HC individual sample means ---
        if wb is not None:
            max_n = max(len(ad_means), len(hc_means))
            xlsx_rows = []
            for i in range(max_n):
                row = []
                row.append(round(ad_means[i], 2) if i < len(ad_means) else "")
                row.append(round(hc_means[i], 2) if i < len(hc_means) else "")
                xlsx_rows.append(row)
            _add_sheet(wb, f"AD_HC_Bar_T{t:02d}", ["AD", "HC"], xlsx_rows)

    return chart_paths


def _add_sheet(wb, sheet_name: str, headers: list[str], rows: list[list]) -> None:
    """Add a sheet to an existing openpyxl Workbook."""
    ws = wb.create_sheet(title=sheet_name)
    for c, h in enumerate(headers, 1):
        ws.cell(1, c, h)
    for r, row_data in enumerate(rows, 2):
        for c, val in enumerate(row_data, 1):
            ws.cell(r, c, val)


def generate_time_series_charts(all_results: list, output_dir: Path, shrink_px: int,
                                wb=None) -> list:
    """Generate time series line charts showing fluorescence over time for all samples."""

    sample_data = {}
    for r in all_results:
        group, pos, name = parse_sample_info(r["filename"])
        key = f"{group}_{pos}"
        sample_data[key] = {
            "group": group, "position": pos, "name": name,
            "timepoints": r["timepoints"], "n_timepoints": r["n_timepoints"],
        }

    ad_samples, hc_samples = _split_ad_hc(sample_data)
    max_t = max(info["n_timepoints"] for info in sample_data.values())

    time_series_charts = []

    # Chart: Combined AD vs HC mean with error bars and fold change annotations
    fig, ax = plt.subplots(figsize=(12, 7))

    # Calculate mean and std for each group at each timepoint
    ad_means, ad_stds, ad_all_vals = [], [], []
    hc_means, hc_stds, hc_all_vals = [], [], []

    for t in range(max_t):
        ad_vals = [info["timepoints"][t]["ring_minus_inner"]
                   for info in ad_samples.values() if t < info["n_timepoints"]]
        hc_vals = [info["timepoints"][t]["ring_minus_inner"]
                   for info in hc_samples.values() if t < info["n_timepoints"]]

        ad_means.append(np.mean(ad_vals) if ad_vals else 0)
        ad_stds.append(np.std(ad_vals) if ad_vals else 0)
        hc_means.append(np.mean(hc_vals) if hc_vals else 0)
        hc_stds.append(np.std(hc_vals) if hc_vals else 0)
        ad_all_vals.append(ad_vals)
        hc_all_vals.append(hc_vals)

    ts = list(range(max_t))
    ax.errorbar(ts, ad_means, yerr=ad_stds, fmt='o-', color='salmon',
               lw=2, markersize=8, capsize=5, label=f'AD (n={len(ad_samples)})',
               alpha=0.8)
    ax.errorbar(ts, hc_means, yerr=hc_stds, fmt='s-', color='skyblue',
               lw=2, markersize=8, capsize=5, label=f'HC (n={len(hc_samples)})',
               alpha=0.8)

    # Add fold change annotations at each timepoint
    y_max = max(max(ad_means) + max(ad_stds) if ad_means else 0,
                max(hc_means) + max(hc_stds) if hc_means else 0)
    for i, (ad_m, hc_m) in enumerate(zip(ad_means, hc_means)):
        if hc_m > 0:
            fold = ad_m / hc_m
            ax.annotate(f'{fold:.2f}×', xy=(i, y_max * 1.05), ha='center',
                       fontsize=10, fontweight='bold', color='darkred',
                       bbox=dict(boxstyle='round', facecolor='lightyellow', alpha=0.7))

    ax.set_xlabel("Timepoint", fontsize=12)
    ax.set_ylabel("Ring-Inner Fluorescence (Mean ± SD)", fontsize=12)
    ax.set_title(f"AD vs HC: Mean Ring-Inner Fluorescence Over Time ({shrink_px}px)", fontsize=14)
    ax.legend(loc='upper right', fontsize=11)
    ax.grid(True, alpha=0.3)
    ax.set_xticks(ts)
    ax.set_ylim(0, y_max * 1.2)
    plt.tight_layout()
    chart_path = output_dir / "comparison_AD_HC_mean_time_series.png"
    plt.savefig(chart_path, dpi=150, bbox_inches='tight')
    plt.close(fig)
    time_series_charts.append(chart_path)

    # --- Export Excel for ring-inner time series ---
    if wb is not None:
        max_ad = max((len(v) for v in ad_all_vals), default=0)
        max_hc = max((len(v) for v in hc_all_vals), default=0)
        ts_headers = ["Timepoint", "AD_Mean", "AD_SD", "AD_N"]
        for i in range(max_ad):
            ts_headers.append(f"AD_Rep{i+1}")
        ts_headers += ["HC_Mean", "HC_SD", "HC_N"]
        for i in range(max_hc):
            ts_headers.append(f"HC_Rep{i+1}")
        ts_headers.append("FoldChange")

        ts_rows = []
        for t in range(max_t):
            row = [f"T{t}", round(ad_means[t], 2), round(ad_stds[t], 2), len(ad_all_vals[t])]
            for i in range(max_ad):
                row.append(round(ad_all_vals[t][i], 2) if i < len(ad_all_vals[t]) else "")
            row += [round(hc_means[t], 2), round(hc_stds[t], 2), len(hc_all_vals[t])]
            for i in range(max_hc):
                row.append(round(hc_all_vals[t][i], 2) if i < len(hc_all_vals[t]) else "")
            fold = round(ad_means[t] / hc_means[t], 2) if hc_means[t] > 0 else ""
            row.append(fold)
            ts_rows.append(row)
        _add_sheet(wb, "TimeSeries_RingInner", ts_headers, ts_rows)

    # Chart: AD vs HC Ring Fluorescence with fold change annotations
    fig, ax = plt.subplots(figsize=(12, 7))

    # Calculate ring mean for each group at each timepoint
    ad_ring_means, ad_ring_stds, ad_ring_all_vals = [], [], []
    hc_ring_means, hc_ring_stds, hc_ring_all_vals = [], [], []

    for t in range(max_t):
        ad_vals = [info["timepoints"][t]["ring_mean"]
                   for info in ad_samples.values() if t < info["n_timepoints"]]
        hc_vals = [info["timepoints"][t]["ring_mean"]
                   for info in hc_samples.values() if t < info["n_timepoints"]]

        ad_ring_means.append(np.mean(ad_vals) if ad_vals else 0)
        ad_ring_stds.append(np.std(ad_vals) if ad_vals else 0)
        hc_ring_means.append(np.mean(hc_vals) if hc_vals else 0)
        hc_ring_stds.append(np.std(hc_vals) if hc_vals else 0)
        ad_ring_all_vals.append(ad_vals)
        hc_ring_all_vals.append(hc_vals)

    ax.errorbar(ts, ad_ring_means, yerr=ad_ring_stds, fmt='o-', color='salmon',
               lw=2, markersize=8, capsize=5, label=f'AD (n={len(ad_samples)})',
               alpha=0.8)
    ax.errorbar(ts, hc_ring_means, yerr=hc_ring_stds, fmt='s-', color='skyblue',
               lw=2, markersize=8, capsize=5, label=f'HC (n={len(hc_samples)})',
               alpha=0.8)

    # Add fold change annotations at each timepoint
    y_max = max(max(ad_ring_means) + max(ad_ring_stds) if ad_ring_means else 0,
                max(hc_ring_means) + max(hc_ring_stds) if hc_ring_means else 0)
    for i, (ad_m, hc_m) in enumerate(zip(ad_ring_means, hc_ring_means)):
        if hc_m > 0:
            fold = ad_m / hc_m
            ax.annotate(f'{fold:.2f}×', xy=(i, y_max * 1.05), ha='center',
                       fontsize=10, fontweight='bold', color='darkred',
                       bbox=dict(boxstyle='round', facecolor='lightyellow', alpha=0.7))

    ax.set_xlabel("Timepoint", fontsize=12)
    ax.set_ylabel("Ring Fluorescence (Mean ± SD)", fontsize=12)
    ax.set_title(f"AD vs HC: Mean Ring Fluorescence Over Time ({shrink_px}px)", fontsize=14)
    ax.legend(loc='upper right', fontsize=11)
    ax.grid(True, alpha=0.3)
    ax.set_xticks(ts)
    ax.set_ylim(0, y_max * 1.2)
    plt.tight_layout()
    chart_path = output_dir / "comparison_AD_HC_ring_time_series.png"
    plt.savefig(chart_path, dpi=150, bbox_inches='tight')
    plt.close(fig)
    time_series_charts.append(chart_path)

    # --- Export Excel for ring time series ---
    if wb is not None:
        max_ad_r = max((len(v) for v in ad_ring_all_vals), default=0)
        max_hc_r = max((len(v) for v in hc_ring_all_vals), default=0)
        ts_r_headers = ["Timepoint", "AD_Mean", "AD_SD", "AD_N"]
        for i in range(max_ad_r):
            ts_r_headers.append(f"AD_Rep{i+1}")
        ts_r_headers += ["HC_Mean", "HC_SD", "HC_N"]
        for i in range(max_hc_r):
            ts_r_headers.append(f"HC_Rep{i+1}")
        ts_r_headers.append("FoldChange")

        ts_r_rows = []
        for t in range(max_t):
            row = [f"T{t}", round(ad_ring_means[t], 2), round(ad_ring_stds[t], 2),
                   len(ad_ring_all_vals[t])]
            for i in range(max_ad_r):
                row.append(round(ad_ring_all_vals[t][i], 2) if i < len(ad_ring_all_vals[t]) else "")
            row += [round(hc_ring_means[t], 2), round(hc_ring_stds[t], 2),
                    len(hc_ring_all_vals[t])]
            for i in range(max_hc_r):
                row.append(round(hc_ring_all_vals[t][i], 2) if i < len(hc_ring_all_vals[t]) else "")
            fold = round(ad_ring_means[t] / hc_ring_means[t], 2) if hc_ring_means[t] > 0 else ""
            row.append(fold)
            ts_r_rows.append(row)
        _add_sheet(wb, "TimeSeries_Ring", ts_r_headers, ts_r_rows)

    return time_series_charts


def generate_html_report(all_results: list, output_dir: Path,
                         chart_paths: tuple, shrink_px: int) -> tuple:
    """Generate an HTML report summarizing all results."""
    bar_chart_list, chart2_list = chart_paths

    # Summary table
    rows = []
    for r in sorted(all_results, key=lambda x: x["filename"]):
        group, pos, name = parse_sample_info(r["filename"])
        t0 = r["timepoints"][0]
        t_last = r["timepoints"][-1]
        decay = t0["corrected_mean"] - t_last["corrected_mean"]
        decay_pct = (decay / t0["corrected_mean"] * 100) if t0["corrected_mean"] != 0 else 0
        rows.append({
            "Sample": name, "Group": group, "Position": pos,
            "Timepoints": r["n_timepoints"],
            "Mask (px)": r["mask_pixels"],
            "Method": r["detection"]["method"],
            "T0 Corrected": f"{t0['corrected_mean']:.1f}",
            "T0 Ring": f"{t0['ring_mean']:.1f}",
            "T0 Inner": f"{t0['inner_mean']:.1f}",
            "T0 Ring-Inner": f"{t0['ring_minus_inner']:.1f}",
            "Decay %": f"{decay_pct:.1f}%",
        })

    df = pd.DataFrame(rows)
    table_html = df.to_html(index=False, classes="data-table", border=0)

    # Per-sample details
    detail_sections = ""
    for r in sorted(all_results, key=lambda x: x["filename"]):
        vis_file = f"{Path(r['filename']).stem}_analysis.png"
        group, pos, name = parse_sample_info(r["filename"])

        tp_rows = ""
        for tp in r["timepoints"]:
            tp_rows += f"""<tr>
                <td>{tp['timepoint']}</td>
                <td>{tp['roi_mean']:.1f}</td>
                <td>{tp['inner_mean']:.1f}</td>
                <td>{tp['ring_mean']:.1f}</td>
                <td>{tp['ring_minus_inner']:.1f}</td>
                <td>{tp['bg_mean']:.1f}</td>
                <td>{tp['corrected_mean']:.1f}</td>
                <td>{tp['roi_pixel_count']}</td>
                <td>{tp['ring_pixel_count']}</td>
            </tr>"""

        detail_sections += f"""
        <div class="sample-detail">
            <h3>{name}</h3>
            <p>Group: <strong>{group}</strong> | Position: {pos} |
               Timepoints: {r['n_timepoints']} |
               Mask: {r['mask_pixels']} px ({r['mask_area_ratio']:.1%}) |
               Inner: {r['inner_pixels']} px | Ring: {r['ring_pixels']} px |
               Method: {r['detection']['method']}</p>
            <img src="{vis_file}" alt="{name} analysis" style="max-width:100%;">
            <table class="data-table" border="0">
                <thead>
                    <tr><th>T</th><th>ROI Mean</th><th>Inner Mean</th><th>Ring Mean</th>
                        <th>Ring-Inner</th><th>BG Mean</th><th>Corrected</th>
                        <th>ROI px</th><th>Ring px</th></tr>
                </thead>
                <tbody>{tp_rows}</tbody>
            </table>
        </div>
        """

    # Export CSVs
    csv_path = output_dir / "summary.csv"
    df.to_csv(csv_path, index=False)

    detail_rows = []
    for r in all_results:
        group, pos, name = parse_sample_info(r["filename"])
        for tp in r["timepoints"]:
            row = {"filename": r["filename"], "group": group, "position": pos, "name": name}
            row.update(tp)
            detail_rows.append(row)
    detail_df = pd.DataFrame(detail_rows)
    detail_csv = output_dir / "all_timepoints.csv"
    detail_df.to_csv(detail_csv, index=False)

    # Generate HTML for AD vs HC bar charts
    bar_charts_html = ""
    for chart_path in bar_chart_list:
        t_num = chart_path.stem.split('T')[-1]
        bar_charts_html += f'''
    <div class="chart-container">
        <h3>AD vs HC Bar Chart (T={t_num})</h3>
        <img src="{chart_path.name}">
    </div>
'''

    # Generate HTML for ring-inner charts
    ring_charts_html = ""
    for chart_path in chart2_list:
        t_num = chart_path.stem.split('T')[-1]
        ring_charts_html += f'''
    <div class="chart-container">
        <h3>Ring-Inner Fluorescence (T={t_num})</h3>
        <img src="{chart_path.name}">
    </div>
'''

    # Generate HTML for time series charts
    time_series_html = """
    <div class="chart-container">
        <h3>AD vs HC: Ring-Inner Fluorescence Over Time</h3>
        <img src="comparison_AD_HC_mean_time_series.png">
    </div>
    <div class="chart-container">
        <h3>AD vs HC: Ring Fluorescence Over Time</h3>
        <img src="comparison_AD_HC_ring_time_series.png">
    </div>
"""

    html = f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
    <meta charset="UTF-8">
    <title>Fluorescence Analysis Report</title>
    <style>
        body {{ font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif;
               max-width: 1200px; margin: 0 auto; padding: 20px; background: #fafafa; }}
        h1 {{ color: #2c3e50; border-bottom: 3px solid #3498db; padding-bottom: 10px; }}
        h2 {{ color: #2c3e50; margin-top: 40px; }}
        h3 {{ color: #34495e; border-left: 4px solid #3498db; padding-left: 12px; }}
        .data-table {{ border-collapse: collapse; width: 100%; margin: 15px 0; font-size: 13px; }}
        .data-table th {{ background: #3498db; color: white; padding: 8px 12px; text-align: left; }}
        .data-table td {{ padding: 6px 12px; border-bottom: 1px solid #ddd; }}
        .data-table tr:hover {{ background: #ecf0f1; }}
        .chart-container {{ text-align: center; margin: 20px 0; }}
        .chart-container img {{ max-width: 100%; border: 1px solid #ddd; border-radius: 4px; }}
        .sample-detail {{ background: white; padding: 20px; margin: 20px 0;
                          border-radius: 8px; box-shadow: 0 2px 4px rgba(0,0,0,0.1); }}
        .sample-detail img {{ border-radius: 4px; margin: 10px 0; }}
        .summary-box {{ background: white; padding: 20px; border-radius: 8px;
                        box-shadow: 0 2px 4px rgba(0,0,0,0.1); margin: 20px 0; }}
        .meta {{ color: #7f8c8d; font-size: 14px; }}
    </style>
</head>
<body>
    <h1>Fluorescence Analysis Report (Ring Analysis, shrink={shrink_px}px)</h1>
    <p class="meta">Generated: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')} |
       Files: {len(all_results)} | Shrink: {shrink_px}px</p>

    <h2>1. Summary</h2>
    <div class="summary-box">
        {table_html}
        <p class="meta">CSV: summary.csv, all_timepoints.csv</p>
    </div>

    <h2>2. Comparison Charts</h2>

    <h3>AD vs HC per Timepoint</h3>
    {bar_charts_html}

    <h3>Per-Sample Comparison</h3>
    {ring_charts_html}

    <h3>Time Series Analysis</h3>
    {time_series_html}

    <h2>3. Individual Sample Analysis</h2>
    {detail_sections}
</body>
</html>"""

    report_path = output_dir / "report.html"
    with open(report_path, "w", encoding="utf-8") as f:
        f.write(html)

    return report_path, csv_path, detail_csv


def main() -> None:
    parser = argparse.ArgumentParser(description="Batch fluorescence analysis and report generation")
    parser.add_argument("--tif-dir", default="tif", help="Directory containing TIF files (default: tif)")
    parser.add_argument("--output-dir", default="results", help="Output directory (default: results)")
    parser.add_argument("--shrink-px", type=int, default=SHRINK_PX,
                        help=f"Pixels to shrink for ring analysis (default: {SHRINK_PX})")
    args = parser.parse_args()

    tif_dir = Path(args.tif_dir)
    output_dir = Path(args.output_dir)

    tif_files = sorted(tif_dir.glob("*.tif"))
    if not tif_files:
        print(f"No TIF files found in {tif_dir}", file=sys.stderr)
        sys.exit(1)

    print(f"Found {len(tif_files)} TIF files in {tif_dir}/")
    print(f"Output: {output_dir}/ | Shrink: {args.shrink_px}px")
    print("=" * 60)

    all_results = []
    failed = []
    for i, tif_file in enumerate(tif_files, 1):
        print(f"\n[{i}/{len(tif_files)}] ", end="")
        result = analyze_tif(str(tif_file), str(output_dir), shrink_px=args.shrink_px)
        if result is not None:
            all_results.append(result)
        else:
            failed.append(tif_file.name)

    print("\n" + "=" * 60)
    print(f"Analyzed: {len(all_results)}/{len(tif_files)} files")
    if failed:
        print(f"Failed: {', '.join(failed)}")

    if not all_results:
        print("No successful analyses.", file=sys.stderr)
        sys.exit(1)

    print("\nGenerating charts...")
    chart1, chart2_list = generate_comparison_charts(all_results, output_dir, args.shrink_px)

    print("Generating report...")
    report_path, csv_path, detail_csv = generate_html_report(
        all_results, output_dir, (chart1, chart2_list), args.shrink_px)

    print(f"\nReport: {report_path}")
    print(f"Summary CSV: {csv_path}")
    print(f"Detail CSV: {detail_csv}")
    print("Done!")


def analyze_all(tif_dir: Path, output_dir: Path, shrink_px: int = SHRINK_PX,
                **kwargs) -> dict:
    """
    可编程调用的批量分析函数。

    Args:
        tif_dir: 包含 TIF 文件的目录
        output_dir: 输出目录
        shrink_px: 环形分析收缩像素
        **kwargs: 额外参数 (目前未使用，保留用于扩展)

    Returns:
        分析结果摘要
    """
    tif_dir = Path(tif_dir)
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    tif_files = sorted(tif_dir.glob("*.tif"))
    if not tif_files:
        return {'success': False, 'error': f'No TIF files found in {tif_dir}'}

    print(f"Found {len(tif_files)} TIF files in {tif_dir}/")
    print(f"Output: {output_dir}/ | Shrink: {shrink_px}px")
    print("=" * 60)

    all_results = []
    failed = []
    for i, tif_file in enumerate(tif_files, 1):
        print(f"\n[{i}/{len(tif_files)}] ", end="")
        result = analyze_tif(str(tif_file), str(output_dir), shrink_px=shrink_px)
        if result is not None:
            all_results.append(result)
        else:
            failed.append(tif_file.name)

    print("\n" + "=" * 60)
    print(f"Analyzed: {len(all_results)}/{len(tif_files)} files")
    if failed:
        print(f"Failed: {', '.join(failed)}")

    if not all_results:
        return {'success': False, 'error': 'No successful analyses'}

    print("\nGenerating charts...")
    chart1, chart2_list = generate_comparison_charts(all_results, output_dir, shrink_px)

    print("Generating report...")
    report_path, csv_path, detail_csv = generate_html_report(
        all_results, output_dir, (chart1, chart2_list), shrink_px)

    print(f"\nReport: {report_path}")
    print(f"Summary CSV: {csv_path}")
    print(f"Detail CSV: {detail_csv}")
    print("Done!")

    return {
        'success': True,
        'n_files': len(tif_files),
        'n_analyzed': len(all_results),
        'n_failed': len(failed),
        'failed': failed,
        'report_path': str(report_path),
        'csv_path': str(csv_path),
        'detail_csv': str(detail_csv),
    }


if __name__ == "__main__":
    main()
