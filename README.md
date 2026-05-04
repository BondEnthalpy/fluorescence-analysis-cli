# FluorScope — Fluorescence Droplet Analysis

液滴荧光显微图像分析工具。同时支持**单液滴**（Nikon ND2 时序数据）和**多液滴**（含 BF.tif 的目录批次）分析；提供统一 CLI 与 GUI 两种使用方式。

## Quick Start

```bash
# 1. 安装依赖
pip install -r requirements_gui.txt

# 2. 启动 GUI（默认打开上次的目录）
./fluorscope gui                # 或 python run_gui.py

# 3. 命令行
./fluorscope pipeline /path/to/nd2_dir          # 单液滴：ND2 → TIFF → 分析
./fluorscope batch    /path/to/multi_root       # 多液滴：批量分析所有子目录
./fluorscope charts   /path/to/results          # 生成 AD/HC 折线对比图
```

## 安装

需要 Python 3.10+。

```bash
pip install -r requirements_gui.txt
chmod +x fluorscope    # 让 ./fluorscope 直接可执行（首次安装）
```

依赖列表：

| 包 | 用途 |
|---|------|
| `nd2` | 读取 Nikon ND2 文件 |
| `tifffile` | OME-TIFF 读写 |
| `opencv-python-headless` | 边缘检测、轮廓分析 |
| `matplotlib` | 生成可视化图表 |
| `numpy` / `pandas` / `scipy` | 数据处理与统计 |
| `customtkinter` | GUI 界面 |
| `Pillow` | GUI 图片显示 |

## 两种分析模式

| 模式 | 输入 | 适用场景 |
|------|------|---------|
| **Single-droplet** | 顶层 `*.nd2` 或 `*.ome.tif`，每个文件一个液滴的多时间点序列 | Nikon ND2 时序数据 |
| **Multi-droplet** | 子目录内含 `BF.tif`（明场） + `30s.tif` / `4min.tif` 等多个时间点 TIF | 大视野多液滴批量观察 |

模式由用户在 GUI / CLI 中显式选择，**不再自动判断**。

## CLI 使用

```bash
fluorscope <command> [args] [--json]
```

| 命令 | 说明 |
|------|------|
| `convert <nd2_dir> <output_dir>` | ND2 → OME-TIFF |
| `analyze <tif_dir> [-o OUT]` | 单液滴 TIF 分析 |
| `multi <sample_dir> [-o OUT]` | 多液滴：单个含 `BF.tif` 的目录 |
| `batch <root_dir> [-o OUT]` | 多液滴：批量处理所有含 `BF.tif` 的子目录 |
| `pipeline <nd2_dir> [-o OUT]` | 单液滴完整流程：ND2 → TIFF → 分析 → 报告 |
| `charts <results_dir>` | 从 `*_multi_stats.json` 生成 AD/HC 对比折线图 |
| `gui [path]` | 启动 GUI（可选起始目录） |

`--json` 标志会向 stdout 输出统一结构 JSON，便于脚本/agent 解析（子分析模块的日志被重定向到 stderr）：

```json
{
  "command": "multi",
  "success": true,
  "message": "Multi-droplet analysis complete: AD-3X1ul",
  "data": {
    "sample": "AD-3X1ul",
    "n_droplets": 103,
    "n_timepoints": 16,
    "results_dir": "/.../output/results"
  }
}
```

失败时返回非零退出码。

### 常用命令示例

```bash
# 单液滴：完整流程
./fluorscope pipeline 单液滴_nd2

# 多液滴：批量分析（自动写入 <root>/output/results）
./fluorscope batch 多液滴_tif

# 生成 AD vs HC 对比折线图（Method 1/2/3 各一张）
./fluorscope charts 多液滴_tif/output/results

# 用 JSON 输出做后续处理
./fluorscope --json batch 多液滴_tif | jq '.data.succeeded'
```

## GUI 使用

```bash
./fluorscope gui [path]      # 或 python run_gui.py [path]
```

### 界面布局

```
┌──────────────────────────────────────────────────────────┐
│ FluorScope │ [路径] [Browse] [Load] │ Single|Multi │ Run...│
├──────────┬───────────────────────────────────────────────┤
│ SAMPLES  │  Detail │ Images │ TIF Viewer │ Charts        │
│ ✓ P1     │                                               │
│ ✓ P2     │  （根据所选标签页显示对应内容）                    │
│ ○ ...    │                                               │
├──────────┴───────────────────────────────────────────────┤
│ [Single|Multi] 状态栏                                     │
└──────────────────────────────────────────────────────────┘
```

| 控件 | 功能 |
|------|------|
| **Browse / Load** | 选择并加载数据目录（默认从上次路径开始） |
| **Single / Multi** | 切换单液滴 / 多液滴模式（持久化保存） |
| **Run Pipeline** *(Single)* | ND2 → TIFF → 单液滴分析 → 报告 |
| **Analyze TIFs** *(Single)* | 仅对已有 TIF 跑单液滴分析 |
| **Run Analysis** *(Multi)* | 批量分析所有含 `BF.tif` 的子目录 |
| **Open Report** | 浏览器打开 `report.html` |

| 标签页 | 内容 |
|--------|------|
| **Detail** | 选中样本的统计 — 单液滴模式显示时间点表格；多液滴模式显示 Method 1/2/3 / Per-Droplet / Size Distribution |
| **Images** | 分析结果可视化图（按宽度自适应，溢出滚动） |
| **TIF Viewer** | 原始 TIF 浏览，含 Min/Max/Auto 灰度调节 |
| **Charts** | Single：`comparison_*.png`；Multi：AD vs HC 时序折线图（Method 1/2/3） |

### 持久化配置

GUI 会把以下配置保存到 `~/.fluorscope/config.json`：

- `last_path`：上次成功加载的目录（启动时自动填入路径栏）
- `mode`：上次使用的模式（Single / Multi）

### 典型工作流

**单液滴：**

1. 切换到 **Single** 模式
2. Browse 选择 `.nd2` 目录 → Load
3. **Run Pipeline** 跑全流程
4. 左侧选样本看 Detail / Images / Charts，**Open Report** 看 HTML 总览

**多液滴：**

1. 切换到 **Multi** 模式
2. Browse 选择含 `BF.tif` 子目录的根目录 → Load
3. **Run Analysis** 批量跑
4. 左侧选样本看 Detail（Method 1/2/3）和 Images
5. Charts 标签页查看 AD vs HC 折线对比图

## 输出文件

```
output/
├── ometif/                              # 单液滴：OME-TIFF 中间文件
└── results/
    ├── *_analysis.png                   # 单液滴：每样本可视化
    ├── *_stats.json                     # 单液滴：每样本统计
    ├── *_multi_analysis.png             # 多液滴：每样本可视化
    ├── *_multi_stats.json               # 多液滴：每样本统计
    ├── multi_method{1,2,3}_AD_vs_HC.png # 多液滴：AD vs HC 折线图
    ├── comparison_*.png                 # 单液滴：对比柱/时序图
    ├── summary.csv / all_timepoints.csv # 单液滴：CSV 汇总
    └── report.html                      # 单液滴：HTML 报告
```

## 分析原理

### 单液滴（`analyze_tif.py`）

1. **边界检测**：从明场通道（C=1, T=0）通过 Canny + 泛洪填充识别液滴轮廓
2. **环形分析**：轮廓向内收缩 `shrink_px`（默认 30 px），分出 Inner 与 Ring 区域
3. **荧光测量**：对每个时间点的荧光通道（C=0）测量 ROI / Inner / Ring Mean
4. **Ring-Inner 差值**：反映边缘与中心的荧光差异

### 多液滴（`analyze_multi_droplet.py`）

1. 从 `BF.tif` 检测多个液滴轮廓（半径 15–200 px）
2. 对每个时间点 TIF 计算三种指标：
   - **Method 1**：每液滴均值 / 总值 → 跨液滴平均
   - **Method 2**：(液滴均值 − 背景均值) → 跨液滴平均
   - **Method 3**：液滴均值 / 背景均值 → 跨液滴平均
3. 时间点文件名按 `30s` / `4min` 等格式自动解析为秒数

## 项目结构

```
├── fluorscope             # 统一 CLI 入口（可执行）
├── run_gui.py             # GUI 启动器
├── gui/
│   ├── app.py             # 主窗口（Single/Multi 模式 + 持久化）
│   ├── widgets.py         # UI 组件
│   └── runner.py          # 后台执行 + 配置 + AD/HC 折线图生成
├── pipeline.py            # 单液滴全流程脚本
├── convert_nd2.py         # ND2 → OME-TIFF
├── analyze_tif.py         # 单液滴单文件分析
├── analyze_multi_droplet.py  # 多液滴目录分析
├── run_all.py             # 单液滴批量分析 + 报告
└── requirements_gui.txt
```
