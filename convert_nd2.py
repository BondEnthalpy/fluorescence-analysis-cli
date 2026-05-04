#!/usr/bin/env python3
"""
ND2 to OME-TIFF 批量转换工具

将 Nikon ND2 显微镜图像文件批量转换为 OME-TIFF 格式。
支持按 XY Position 分割输出独立文件。
"""

import sys
from pathlib import Path
from typing import Optional, List
from dataclasses import dataclass
import nd2
import numpy as np
import tifffile


def convert_nd2_to_ometiff(input_path: Path, output_dir: Path) -> List[str]:
    """
    将单个 ND2 文件转换为 OME-TIFF 格式。
    如果包含多个 XY Position，则分割为多个独立文件。

    Args:
        input_path: 输入的 ND2 文件路径
        output_dir: 输出目录

    Returns:
        输出文件路径列表

    Raises:
        Exception: 转换过程中出现的任何错误
    """
    output_files = []

    with nd2.ND2File(input_path) as nd2_file:
        sizes = nd2_file.sizes

        # 检查是否有多个 Position
        num_positions = sizes.get('P', 1)

        if num_positions <= 1:
            # 单个 Position，直接输出
            output_path = output_dir / f"{input_path.stem}.ome.tif"
            nd2_file.write_tiff(output_path, include_unstructured_metadata=True)
            output_files.append(str(output_path))
        else:
            # 多个 Position，分割输出
            # 获取维度顺序，如 ('T', 'P', 'C', 'Y', 'X')
            dim_order = tuple(sizes.keys())

            # 读取完整数据
            data = nd2_file.asarray()

            # 找到 P 维度的索引位置
            p_axis = dim_order.index('P')

            # 构建不含 P 的维度顺序字符串
            dims_without_p = ''.join([d for d in dim_order if d != 'P'])

            for p_idx in range(num_positions):
                # 按位置切片
                pos_data = np.take(data, p_idx, axis=p_axis)

                # 构建输出文件名
                output_path = output_dir / f"{input_path.stem}_P{p_idx+1}.ome.tif"

                # 写入 OME-TIFF
                tifffile.imwrite(
                    output_path,
                    pos_data,
                    photometric='minisblack',
                    metadata={'axes': dims_without_p}
                )
                output_files.append(str(output_path))

    return output_files


@dataclass
class ConversionResult:
    """转换结果"""
    success: bool
    input_file: str
    output_files: Optional[List[str]] = None
    error: Optional[str] = None


def batch_convert(input_dir: Path, output_dir: Path) -> List[ConversionResult]:
    """
    批量转换目录下的所有 ND2 文件。

    Args:
        input_dir: 包含 ND2 文件的输入目录
        output_dir: 输出目录

    Returns:
        转换结果列表
    """
    # 确保输出目录存在
    output_dir.mkdir(parents=True, exist_ok=True)

    # 查找所有 ND2 文件
    nd2_files = sorted(input_dir.glob('*.nd2'))

    if not nd2_files:
        print(f"警告: 在 {input_dir} 中未找到 ND2 文件")
        return []

    results = []

    for i, nd2_file in enumerate(nd2_files, 1):
        print(f"[{i}/{len(nd2_files)}] 正在转换: {nd2_file.name}")

        try:
            output_files = convert_nd2_to_ometiff(nd2_file, output_dir)
            results.append(ConversionResult(
                success=True,
                input_file=str(nd2_file),
                output_files=output_files
            ))
            for out_file in output_files:
                print(f"  ✓ 成功: {Path(out_file).name}")
        except Exception as e:
            error_msg = str(e)
            results.append(ConversionResult(
                success=False,
                input_file=str(nd2_file),
                error=error_msg
            ))
            print(f"  ✗ 失败: {error_msg}")

    return results


def print_summary(results: List[ConversionResult]) -> None:
    """
    打印转换汇总报告。

    Args:
        results: 转换结果列表
    """
    print("\n" + "=" * 50)
    print("转换报告")
    print("=" * 50)

    success_count = sum(1 for r in results if r.success)
    fail_count = len(results) - success_count
    total_outputs = sum(len(r.output_files) if r.output_files else 0 for r in results if r.success)

    print(f"输入文件: {len(results)} 个")
    print(f"成功: {success_count} 个")
    print(f"失败: {fail_count} 个")
    print(f"输出文件: {total_outputs} 个")

    if fail_count > 0:
        print("\n失败文件列表:")
        for r in results:
            if not r.success:
                print(f"  - {Path(r.input_file).name}")
                print(f"    原因: {r.error}")

    print("=" * 50)


def main():
    """主程序入口"""
    if len(sys.argv) != 3:
        print("用法: python convert_nd2.py <input_dir> <output_dir>")
        print("示例: python convert_nd2.py /path/to/nd2/files /path/to/output")
        sys.exit(1)

    input_dir = Path(sys.argv[1])
    output_dir = Path(sys.argv[2])

    # 验证输入目录
    if not input_dir.exists():
        print(f"错误: 输入目录不存在: {input_dir}")
        sys.exit(1)

    if not input_dir.is_dir():
        print(f"错误: 输入路径不是目录: {input_dir}")
        sys.exit(1)

    print(f"输入目录: {input_dir}")
    print(f"输出目录: {output_dir}")
    print("-" * 50)

    # 执行批量转换
    results = batch_convert(input_dir, output_dir)

    # 打印汇总报告
    print_summary(results)

    # 返回适当的退出码
    fail_count = sum(1 for r in results if not r.success)
    sys.exit(0 if fail_count == 0 else 1)


if __name__ == "__main__":
    main()
