#!/usr/bin/env python3
"""
ND2 荧光分析全流程脚本

完整工作流: ND2 → OME-TIFF → 荧光分析 → 报告生成
"""

import sys
import argparse
from pathlib import Path
from typing import List, Optional

# 导入转换和分析模块
from convert_nd2 import batch_convert as convert_nd2_batch
from run_all import analyze_all


def run_pipeline(
    nd2_dir: Path,
    output_dir: Path,
    shrink_px: int = 30,
    keep_tif: bool = True,
    analyze_args: Optional[dict] = None
) -> dict:
    """
    执行完整的 ND2 荧光分析流程。

    Args:
        nd2_dir: 包含 ND2 文件的目录
        output_dir: 输出目录
        shrink_px: 环形分析收缩像素
        keep_tif: 是否保留中间 OME-TIFF 文件
        analyze_args: 额外的分析参数

    Returns:
        流程结果摘要
    """
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    # 中间 TIFF 文件目录
    tif_dir = output_dir / "ometif"
    tif_dir.mkdir(exist_ok=True)

    # 分析结果目录
    results_dir = output_dir / "results"

    results = {
        'nd2_dir': str(nd2_dir),
        'output_dir': str(output_dir),
        'conversion': None,
        'analysis': None
    }

    # ===== 步骤 1: ND2 → OME-TIFF =====
    print("\n" + "=" * 60)
    print("步骤 1/2: ND2 → OME-TIFF 转换")
    print("=" * 60)

    conversion_results = convert_nd2_batch(nd2_dir, tif_dir)
    results['conversion'] = {
        'total': len(conversion_results),
        'success': sum(1 for r in conversion_results if r.success),
        'failed': sum(1 for r in conversion_results if not r.success),
        'output_files': [f for r in conversion_results if r.output_files for f in r.output_files]
    }

    if not results['conversion']['output_files']:
        print("错误: 没有成功转换任何 ND2 文件")
        return results

    # ===== 步骤 2: 荧光分析 =====
    print("\n" + "=" * 60)
    print("步骤 2/2: 荧光分析")
    print("=" * 60)

    analyze_args = analyze_args or {}
    analysis_results = analyze_all(
        tif_dir=tif_dir,
        output_dir=results_dir,
        shrink_px=shrink_px
    )
    results['analysis'] = analysis_results

    # ===== 清理 =====
    if not keep_tif:
        print("\n清理中间文件...")
        for f in tif_dir.glob("*.tif"):
            f.unlink()
        tif_dir.rmdir()

    # ===== 汇总报告 =====
    print("\n" + "=" * 60)
    print("流程完成")
    print("=" * 60)
    print(f"ND2 输入: {results['conversion']['total']} 个")
    print(f"转换成功: {results['conversion']['success']} 个")
    print(f"OME-TIFF 生成: {len(results['conversion']['output_files'])} 个")
    print(f"分析结果目录: {results_dir}")
    print("=" * 60)

    return results


def main():
    parser = argparse.ArgumentParser(
        description='ND2 荧光分析全流程: ND2 → OME-TIFF → 分析 → 报告'
    )
    parser.add_argument('nd2_dir', type=str, help='包含 ND2 文件的目录')
    parser.add_argument('output_dir', type=str, help='输出目录')
    parser.add_argument('--shrink-px', type=int, default=30,
                        help='环形分析收缩像素 (default: 30)')
    parser.add_argument('--keep-tif', action='store_true', default=True,
                        help='保留中间 OME-TIFF 文件 (default: True)')
    parser.add_argument('--no-keep-tif', action='store_true',
                        help='删除中间 OME-TIFF 文件')

    # 分析参数
    parser.add_argument('--blur-k', type=int, default=9)
    parser.add_argument('--canny-low', type=int, default=10)
    parser.add_argument('--canny-high', type=int, default=50)
    parser.add_argument('--dilate-iter', type=int, default=2)
    parser.add_argument('--close-k', type=int, default=11)
    parser.add_argument('--close-iter', type=int, default=3)
    parser.add_argument('--min-area', type=float, default=0.15)
    parser.add_argument('--max-area', type=float, default=0.55)
    parser.add_argument('--min-solidity', type=float, default=0.97)

    args = parser.parse_args()

    nd2_dir = Path(args.nd2_dir)
    output_dir = Path(args.output_dir)

    if not nd2_dir.exists():
        print(f"错误: 输入目录不存在: {nd2_dir}")
        sys.exit(1)

    analyze_args = {
        'blur_k': args.blur_k,
        'canny_low': args.canny_low,
        'canny_high': args.canny_high,
        'dilate_iter': args.dilate_iter,
        'close_k': args.close_k,
        'close_iter': args.close_iter,
        'min_area': args.min_area,
        'max_area': args.max_area,
        'min_solidity': args.min_solidity,
    }

    keep_tif = not args.no_keep_tif

    results = run_pipeline(
        nd2_dir=nd2_dir,
        output_dir=output_dir,
        shrink_px=args.shrink_px,
        keep_tif=keep_tif,
        analyze_args=analyze_args
    )

    # 返回码
    if results['conversion']['failed'] > 0:
        sys.exit(1)
    sys.exit(0)


if __name__ == "__main__":
    main()
