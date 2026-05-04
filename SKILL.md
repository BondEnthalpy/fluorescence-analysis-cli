---
name: tif-fluorescence
description: "Analyze dual-channel TIF microscopy files: detect droplet boundaries from brightfield, measure fluorescence intensity (ROI/inner/ring), generate visualizations and reports. Also supports ND2 to OME-TIFF conversion and full pipeline. Use when user has .nd2, .tif, or .ome.tif files for fluorescence analysis."
---

# TIF Fluorescence Droplet Analysis

## Overview

Analyzes dual-channel TIF microscopy files where:
- **Channel 0** (even pages): Fluorescence images
- **Channel 1** (odd pages): Brightfield images for boundary detection

The workflow:
1. Detect droplet boundary from brightfield (C=1, T=0) via Canny edge detection + flood fill
2. Create ring mask by eroding boundary inward (default 30px)
3. Measure fluorescence (C=0) for each timepoint: Full ROI, Inner, Ring, and ROI-Inner difference
4. Generate visualization PNG + stats JSON

## Full Pipeline (ND2 → Analysis)

Supports complete workflow from Nikon ND2 files:

```
ND2 file → OME-TIFF conversion → Fluorescence analysis → Report
```

## Scripts Location

The analysis scripts are located in the **current working directory** (project root):
- `convert_nd2.py` — ND2 to OME-TIFF conversion
- `analyze_tif.py` — Single-file analysis
- `run_all.py` — Batch analysis + HTML report generation
- `pipeline.py` — Full pipeline: ND2 → OME-TIFF → Analysis → Report

## Single File Analysis

```bash
# Auto-tune (default) — tries parameter combinations automatically
python analyze_tif.py <tif_file> [--output-dir results] [--shrink-px 30]

# Explicit parameters (for retry on failed/suboptimal files)
python analyze_tif.py <tif_file> \
    --blur-k 15 --canny-low 10 --canny-high 50 \
    --dilate-iter 5 --close-k 21 --close-iter 6

# Relax quality thresholds
python analyze_tif.py <tif_file> --min-solidity 0.93 --max-area 0.60
```

## Batch Analysis

```bash
# Analyze all TIF files in tif/ directory, generate HTML report
python run_all.py [--tif-dir tif] [--output-dir results] [--shrink-px 30]
```

## Output Files

| File | Description |
|------|-------------|
| `*_analysis.png` | Visualization: brightfield+contours, ring mask, fluorescence frames, time-series chart |
| `*_stats.json` | Full statistics per timepoint (ROI/inner/ring means, bg, corrected) |
| `*_FAILED.json` | Failure info with hints for parameter tuning (only when detection fails) |
| `report.html` | Consolidated HTML report (batch mode only) |
| `summary.csv` | One-row-per-file summary (batch mode) |
| `all_timepoints.csv` | All timepoint data for downstream analysis (batch mode) |

## Edge Detection Parameters

| Parameter | CLI Flag | Default | Description |
|-----------|----------|---------|-------------|
| blur_k | `--blur-k` | 9 | Gaussian blur kernel size (odd number) |
| canny_low | `--canny-low` | 10 | Canny edge detector low threshold |
| canny_high | `--canny-high` | 50 | Canny edge detector high threshold |
| dilate_iter | `--dilate-iter` | 2 | Edge dilation iterations (fills small gaps) |
| close_k | `--close-k` | 11 | Morphological close kernel size (bridges larger gaps) |
| close_iter | `--close-iter` | 3 | Morphological close iterations |
| min_area | `--min-area` | 0.15 | Minimum acceptable ROI area ratio |
| max_area | `--max-area` | 0.55 | Maximum acceptable ROI area ratio |
| min_solidity | `--min-solidity` | 0.97 | Minimum contour solidity (rejects irregular shapes) |
| shrink_px | `--shrink-px` | 30 | Pixels to erode inward for ring analysis |

## Measurements Explained

- **ROI Mean**: Average fluorescence of all pixels inside the detected boundary
- **Inner Mean**: Average fluorescence after eroding boundary inward by `shrink_px`
- **Ring Mean**: Average fluorescence of the ring region (boundary minus inner)
- **ROI - Inner**: `ROI Mean - Inner Mean` — indicates edge vs center fluorescence difference
- **BG Mean**: Average fluorescence outside the boundary (background)
- **Corrected Mean**: `ROI Mean - BG Mean` — background-subtracted fluorescence

## Agent Retry Workflow for Failed Detections

When auto-tune fails, a `_FAILED.json` file is generated with a `hint` field. Follow this process:

1. **Check the FAILED.json** for the hint
2. **Try relaxing solidity**: `--min-solidity 0.93` (allows slightly irregular contours)
3. **Try expanding area range**: `--max-area 0.60` (for larger droplets)
4. **Try explicit params** with more aggressive gap closing:
   - Increase `--dilate-iter` (e.g., 5) — fills gaps without distorting shape
   - Increase `--close-k` (e.g., 31, 41) — bridges larger gaps but may distort
   - Increase `--close-iter` (e.g., 6) — more closing iterations
   - Lower `--canny-high` (e.g., 30) — detects weaker edges
5. **Verify visually**: Always check the `_analysis.png` after each attempt
6. **Prefer higher dilate over larger close_k** — dilation fills gaps cleanly while large close kernels can distort the contour shape

### Parameter Tuning Priority (least to most aggressive)

```
dilate_iter: 2 → 3 → 4 → 5        (safe: fills gaps without shape change)
close_k:     11 → 15 → 21 → 31    (moderate: may smooth corners)
close_iter:  3 → 4 → 5 → 6        (moderate: more smoothing)
canny_low/high: 10/50 → 10/30     (aggressive: detects weaker edges)
close_k:     41 → 51 → 61         (aggressive: significant shape distortion risk)
min_solidity: 0.97 → 0.93 → 0.90  (last resort: accepts irregular contours)
```

## Quality Metrics

- **Solidity** = contour area / convex hull area. Good droplets have solidity > 0.99. Values below 0.97 indicate significant boundary irregularities (bumps, indentations).
- **Area ratio** = mask pixels / total pixels. Typical droplets occupy 30-40% of the image. Values outside 15-55% may indicate detection errors.

## ND2 to OME-TIFF Conversion

Convert Nikon ND2 files to OME-TIFF format before analysis.

```bash
# Single ND2 file
python convert_nd2.py <input_dir> <output_dir>

# Example
python convert_nd2.py /path/to/nd2/files /path/to/output
```

Features:
- Batch conversion of all ND2 files in a directory
- Automatic splitting by XY Position (multi-position files become separate outputs)
- Full metadata preservation (channels, timepoints, Z-stack, pixel size, instrument info)

## Full Pipeline (ND2 → Analysis)

Run the complete workflow from ND2 files to analysis reports in one command.

```bash
# Basic usage
python pipeline.py <nd2_dir> <output_dir>

# With custom parameters
python pipeline.py <nd2_dir> <output_dir> \
    --shrink-px 30 \
    --min-solidity 0.95 \
    --keep-tif

# Clean up intermediate TIFF files after analysis
python pipeline.py <nd2_dir> <output_dir> --no-keep-tif
```

Output structure:
```
output_dir/
├── ometif/           # Intermediate OME-TIFF files (if --keep-tif)
│   ├── sample1.ome.tif
│   └── sample2_P1.ome.tif
└── results/          # Analysis results
    ├── *_analysis.png
    ├── *_stats.json
    ├── report.html
    ├── summary.csv
    └── all_timepoints.csv
```

## Dependencies

```
pip install tifffile opencv-python-headless matplotlib numpy pandas nd2
```
