"""
导出功能模块
支持将仿真结果导出为JSON、CSV和文本报告
"""

import json
import csv
from pathlib import Path
from typing import Optional

from src.models import BufferResult


class ExportError(Exception):
    """导出异常"""
    pass


def export_result_json(buffer_result: BufferResult, output_path: str) -> None:
    """
    将缓冲库存计算结果导出为JSON文件

    Args:
        buffer_result: 缓冲库存计算结果
        output_path: 输出文件路径

    Raises:
        ExportError: 导出失败时抛出
    """
    try:
        result_dict = buffer_result.to_dict()
        with open(output_path, 'w', encoding='utf-8') as f:
            json.dump(result_dict, f, ensure_ascii=False, indent=2)
    except (IOError, TypeError) as e:
        raise ExportError(f"导出JSON失败: {e}")


def export_result_csv(buffer_result: BufferResult, output_path: str) -> None:
    """
    将缓冲库存计算结果导出为CSV文件

    Args:
        buffer_result: 缓冲库存计算结果
        output_path: 输出文件路径

    Raises:
        ExportError: 导出失败时抛出
    """
    try:
        result_dict = buffer_result.to_dict()
        fieldnames = [
            "avg_queue_length",
            "prob_delay",
            "recommended_buffer",
            "utilization_rate",
            "percentile_95_queue",
            "risk_level"
        ]
        with open(output_path, 'w', encoding='utf-8', newline='') as f:
            writer = csv.DictWriter(f, fieldnames=fieldnames)
            writer.writeheader()
            writer.writerow(result_dict)
    except (IOError, TypeError) as e:
        raise ExportError(f"导出CSV失败: {e}")


def export_full_report_text(report_str: str, output_path: str) -> None:
    """
    将完整文本报告导出为文件

    Args:
        report_str: 报告文本内容
        output_path: 输出文件路径

    Raises:
        ExportError: 导出失败时抛出
    """
    try:
        with open(output_path, 'w', encoding='utf-8') as f:
            f.write(report_str)
    except IOError as e:
        raise ExportError(f"导出文本报告失败: {e}")


def export_buffer_result_all(
    buffer_result: BufferResult,
    report_str: str,
    output_dir: str,
    base_filename: str = "cssd_result"
) -> dict:
    """
    导出所有格式的结果文件

    Args:
        buffer_result: 缓冲库存计算结果
        report_str: 完整报告文本
        output_dir: 输出目录
        base_filename: 基础文件名

    Returns:
        包含各文件路径的字典
    """
    output_path = Path(output_dir)
    output_path.mkdir(parents=True, exist_ok=True)

    json_path = output_path / f"{base_filename}.json"
    csv_path = output_path / f"{base_filename}.csv"
    txt_path = output_path / f"{base_filename}_report.txt"

    export_result_json(buffer_result, str(json_path))
    export_result_csv(buffer_result, str(csv_path))
    export_full_report_text(report_str, str(txt_path))

    return {
        "json": str(json_path),
        "csv": str(csv_path),
        "txt": str(txt_path)
    }