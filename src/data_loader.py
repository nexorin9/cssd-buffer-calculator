"""
数据导入模块
支持从CSV/Excel导入历史手术量和CSSD配置参数
"""

import csv
import os
from typing import Dict, List, Optional, Tuple
from datetime import datetime
import random

from .models import SurgeryStats, CssdConfig, ValidationError


class DataLoadError(Exception):
    """数据加载异常，提供友好的错误信息和解决建议"""

    def __init__(self, message: str, filepath: str = None, suggestion: str = None):
        self.filepath = filepath
        self.suggestion = suggestion
        super().__init__(message)

    def __str__(self):
        msg = super().__str__()
        if self.suggestion:
            msg += f"\n💡 建议: {self.suggestion}"
        return msg


def load_surgery_stats_csv(filepath: str) -> Tuple[List[float], Dict[str, float]]:
    """
    解析历史每日手术量CSV文件

    Args:
        filepath: CSV文件路径
        CSV格式: date,count 或 date,surgery_count

    Returns:
        (daily_counts, monthly_totals) - 每日手术量列表和月度总量字典

    Raises:
        DataLoadError: 文件不存在或格式错误
    """
    if not os.path.exists(filepath):
        raise DataLoadError(
            f"文件不存在: {filepath}",
            filepath=filepath,
            suggestion=f"请检查文件路径是否正确。示例: data/sample_surgery_daily.csv"
        )

    daily_counts = []
    monthly_totals: Dict[int, List[float]] = {}

    try:
        with open(filepath, 'r', encoding='utf-8') as f:
            reader = csv.DictReader(f)
            for row in reader:
                # 支持多种列名
                count_key = None
                for key in ['count', 'surgery_count', 'surgery_count', '手术量', 'count']:
                    if key in row:
                        count_key = key
                        break

                if count_key is None:
                    raise DataLoadError(
                        f"CSV缺少手术量列。检测到的列名: {list(row.keys())}",
                        filepath=filepath,
                        suggestion="CSV应包含 date 和 count/surgery_count 列，或使用中文列名如'日期'和'手术量'"
                    )

                try:
                    count = float(row[count_key])
                    if count < 0:
                        continue  # 跳过负数
                    daily_counts.append(count)

                    # 按月份归档
                    date_str = row.get('date', row.get('日期', ''))
                    if date_str:
                        try:
                            month = datetime.strptime(date_str, '%Y-%m-%d').month
                        except ValueError:
                            try:
                                month = datetime.strptime(date_str, '%Y/%m/%d').month
                            except ValueError:
                                month = (datetime.strptime(date_str, '%Y%m%d').month
                                        if len(date_str) == 8 else 1)
                        if month not in monthly_totals:
                            monthly_totals[month] = []
                        monthly_totals[month].append(count)
                except (ValueError, KeyError) as e:
                    raise DataLoadError(
                        f"数据解析错误: 行 {row}，错误: {e}",
                        filepath=filepath,
                        suggestion="请检查数据格式是否正确，数值列应为数字类型"
                    )

        if not daily_counts:
            raise DataLoadError(
                "CSV文件中没有有效数据（所有行都被跳过或格式错误）",
                filepath=filepath,
                suggestion="请确保CSV包含有效的手术量数据，且日期格式为 YYYY-MM-DD、YYYY/MM/DD 或 YYYYMMDD"
            )

        return daily_counts, monthly_totals

    except UnicodeDecodeError:
        # 尝试GBK编码
        try:
            with open(filepath, 'r', encoding='gbk') as f:
                reader = csv.DictReader(f)
                for row in reader:
                    count_key = None
                    for key in ['count', 'surgery_count', 'surgery_count', '手术量', 'count']:
                        if key in row:
                            count_key = key
                            break
                    if count_key is None:
                        raise DataLoadError(
                            f"CSV缺少手术量列。检测到的列名: {list(row.keys())}",
                            filepath=filepath,
                            suggestion="CSV应包含 date 和 count/surgery_count 列，或使用中文列名如'日期'和'手术量'"
                        )
                    try:
                        count = float(row[count_key])
                        if count < 0:
                            continue
                        daily_counts.append(count)
                    except (ValueError, KeyError):
                        raise DataLoadError(
                            f"数据解析错误: {row}",
                            filepath=filepath,
                            suggestion="请检查数据格式是否正确"
                        )
            return daily_counts, monthly_totals
        except UnicodeDecodeError:
            raise DataLoadError(
                f"文件编码错误：无法使用 UTF-8 或 GBK 编码解析文件",
                filepath=filepath,
                suggestion="请将文件保存为 UTF-8 编码，或确保文件只包含中文和标准ASCII字符"
            )


def calculate_monthly_distribution(daily_data: List[float], monthly_totals: Dict[int, List[float]]) -> Dict[int, float]:
    """
    计算月度分布系数

    月度分布系数 = 该月日均手术量 / 整体日均手术量
    系数>1表示该月手术量高于平均水平

    Args:
        daily_data: 所有日手术量列表
        monthly_totals: 月度归档数据 {月份: [日手术量列表]}

    Returns:
        {月份: 分布系数}
    """
    if not daily_data:
        return {m: 1.0 for m in range(1, 13)}

    overall_avg = sum(daily_data) / len(daily_data)
    if overall_avg == 0:
        return {m: 1.0 for m in range(1, 13)}

    distribution = {}
    for month in range(1, 13):
        if month in monthly_totals and monthly_totals[month]:
            month_avg = sum(monthly_totals[month]) / len(monthly_totals[month])
            distribution[month] = round(month_avg / overall_avg, 3)
        else:
            distribution[month] = 1.0  # 默认值

    return distribution


def calculate_seasonal_factors(daily_data: List[float], monthly_totals: Dict[int, List[float]]) -> Dict[int, float]:
    """
    计算季节系数（月度波动系数）

    季节系数基于月度方差：波动大的月份系数更高
    用于在高峰季节建议更高的缓冲库存

    Args:
        daily_data: 所有日手术量列表
        monthly_totals: 月度归档数据

    Returns:
        {月份: 季节系数}，系数范围约在0.8-1.3之间
    """
    if not daily_data:
        return {m: 1.0 for m in range(1, 13)}

    overall_avg = sum(daily_data) / len(daily_data)
    if overall_avg == 0:
        return {m: 1.0 for m in range(1, 13)}

    # 计算整体标准差
    variance = sum((x - overall_avg) ** 2 for x in daily_data) / len(daily_data)
    overall_std = variance ** 0.5

    seasonal_factors = {}
    for month in range(1, 13):
        if month in monthly_totals and len(monthly_totals[month]) >= 3:
            month_data = monthly_totals[month]
            month_avg = sum(month_data) / len(month_data)
            # 月度标准差
            month_variance = sum((x - month_avg) ** 2 for x in month_data) / len(month_data)
            month_std = month_variance ** 0.5

            # 季节系数：基准值1.0，波动越大系数越高（上限1.3）
            if overall_std > 0:
                volatility_ratio = month_std / overall_std
                seasonal_factors[month] = round(min(1.0 + (volatility_ratio - 1) * 0.3, 1.3), 3)
            else:
                seasonal_factors[month] = 1.0
        else:
            seasonal_factors[month] = 1.0

    return seasonal_factors


def load_cssd_config_csv(filepath: str) -> Dict:
    """
    解析CSSD配置CSV文件

    CSV格式: sterilizer_count,service_time_avg,service_time_std
    或: 消毒锅数量,平均服务时间,服务时间标准差

    Args:
        filepath: CSV文件路径

    Returns:
        包含 sterilizer_count, service_time_avg, service_time_std 的字典

    Raises:
        DataLoadError: 文件不存在或格式错误
    """
    if not os.path.exists(filepath):
        raise DataLoadError(
            f"文件不存在: {filepath}",
            filepath=filepath,
            suggestion=f"请检查文件路径是否正确。示例: data/sample_cssd_config.csv"
        )

    try:
        with open(filepath, 'r', encoding='utf-8') as f:
            reader = csv.DictReader(f)
            rows = list(reader)

            if not rows:
                raise DataLoadError(
                    "CSV文件为空",
                    filepath=filepath,
                    suggestion="请确保CSV文件包含至少一行配置数据"
                )

            row = rows[0]

            # 列名映射
            sterilizer_key = None
            service_time_key = None
            service_std_key = None

            for key in row.keys():
                key_lower = key.lower()
                if 'sterilizer' in key_lower or '锅' in key:
                    sterilizer_key = key
                elif 'service' in key_lower or '服务时间' in key:
                    if 'std' in key_lower or '标准' in key:
                        service_std_key = key
                    else:
                        service_time_key = key

            if sterilizer_key is None or service_time_key is None:
                raise DataLoadError(
                    f"CSV缺少必要列。检测到的列名: {list(row.keys())}",
                    filepath=filepath,
                    suggestion="CSV应包含: sterilizer_count(消毒锅数量), service_time_avg(平均服务时间), [service_time_std(服务时间标准差)]"
                )

            try:
                sterilizer_count = int(row[sterilizer_key])
                if sterilizer_count < 1:
                    raise DataLoadError(
                        f"消毒锅数量必须 >= 1，当前值: {sterilizer_count}",
                        filepath=filepath,
                        suggestion="请确保 sterilizer_count 列的值 >= 1"
                    )
            except ValueError:
                raise DataLoadError(
                    f"消毒锅数量必须是整数，当前值: {row[sterilizer_key]}",
                    filepath=filepath,
                    suggestion="请确保 sterilizer_count 列为整数类型"
                )

            try:
                service_time_avg = float(row[service_time_key])
                if service_time_avg <= 0:
                    raise DataLoadError(
                        f"平均服务时间必须 > 0，当前值: {service_time_avg}",
                        filepath=filepath,
                        suggestion="请确保 service_time_avg 列的值 > 0"
                    )
            except ValueError:
                raise DataLoadError(
                    f"平均服务时间必须是数字，当前值: {row[service_time_key]}",
                    filepath=filepath,
                    suggestion="请确保 service_time_avg 列为数值类型"
                )

            config = {
                'sterilizer_count': sterilizer_count,
                'service_time_avg': service_time_avg,
            }

            if service_std_key:
                try:
                    config['service_time_std'] = float(row[service_std_key])
                except ValueError:
                    config['service_time_std'] = 5.0  # 默认值
            else:
                config['service_time_std'] = 5.0  # 默认值

            return config

    except UnicodeDecodeError:
        try:
            with open(filepath, 'r', encoding='gbk') as f:
                reader = csv.DictReader(f)
                rows = list(reader)
                if not rows:
                    raise DataLoadError(
                        "CSV文件为空",
                        filepath=filepath,
                        suggestion="请确保CSV文件包含至少一行配置数据"
                    )
                row = rows[0]
                # ... 同样的解析逻辑
                sterilizer_key = None
                service_time_key = None
                service_std_key = None
                for key in row.keys():
                    key_lower = key.lower()
                    if 'sterilizer' in key_lower or '锅' in key:
                        sterilizer_key = key
                    elif 'service' in key_lower or '服务时间' in key:
                        if 'std' in key_lower or '标准' in key:
                            service_std_key = key
                        else:
                            service_time_key = key
                if sterilizer_key is None or service_time_key is None:
                    raise DataLoadError(
                        f"CSV缺少必要列",
                        filepath=filepath,
                        suggestion="CSV应包含: sterilizer_count, service_time_avg"
                    )
                config = {
                    'sterilizer_count': int(row[sterilizer_key]),
                    'service_time_avg': float(row[service_time_key]),
                    'service_time_std': float(row[service_std_key]) if service_std_key else 5.0,
                }
                return config
        except UnicodeDecodeError:
            raise DataLoadError(
                f"文件编码错误：无法使用 UTF-8 或 GBK 编码解析文件",
                filepath=filepath,
                suggestion="请将文件保存为 UTF-8 编码"
            )


def validate_data(surgery_stats: SurgeryStats, cssd_config: CssdConfig) -> Tuple[bool, List[str]]:
    """
    校验数据完整性

    Args:
        surgery_stats: 手术统计数据
        cssd_config: CSSD配置

    Returns:
        (是否通过, 错误信息列表)
    """
    errors = []

    # 检查日均手术量
    if surgery_stats.daily_avg <= 0:
        errors.append("日均手术量必须大于0")

    # 检查月度分布系数
    for month, factor in surgery_stats.monthly_distribution.items():
        if factor <= 0:
            errors.append(f"月份{month}的分布系数必须大于0")
        if factor > 3:
            errors.append(f"月份{month}的分布系数异常偏高({factor})，请检查数据")

    # 检查季节系数
    for month, factor in surgery_stats.seasonal_factors.items():
        if factor < 0.5 or factor > 2.0:
            errors.append(f"月份{month}的季节系数({factor})超出合理范围[0.5,2.0]，请检查数据")

    # 检查CSSD配置
    if cssd_config.sterilizer_count < 1:
        errors.append("消毒锅数量必须>=1")
    if cssd_config.service_time_avg <= 0:
        errors.append("平均服务时间必须>0")
    if cssd_config.service_time_std < 0:
        errors.append("服务时间标准差必须>=0")

    # 检验系统稳定性（粗略）
    # 如果月均手术量对应的日到达率 > CSSD日服务能力，给出警告
    daily_service_capacity = cssd_config.sterilizer_count * (24 * 60 / cssd_config.service_time_avg)
    if surgery_stats.daily_avg > daily_service_capacity * 0.9:
        errors.append(f"警告: 日均手术量({surgery_stats.daily_avg})接近CSSD日服务能力({daily_service_capacity:.0f})，系统可能过载")

    return len(errors) == 0, errors


def generate_sample_data(
    days: int = 90,
    base_daily_avg: float = 20.0,
    sterilizer_count: int = 3,
    service_time_avg: float = 30.0
) -> Tuple[SurgeryStats, CssdConfig]:
    """
    生成示例数据用于演示

    Args:
        days: 生成天数
        base_daily_avg: 基础日均手术量
        sterilizer_count: 消毒锅数量
        service_time_avg: 平均服务时间（分钟）

    Returns:
        (SurgeryStats, CssdConfig)
    """
    random.seed(42)  # 保证可复现

    # 生成90天的手术数据，模拟月度波动
    daily_counts = []
    monthly_totals: Dict[int, List[float]] = {}

    for day in range(days):
        month = (day // 30) + 1  # 简单按月分配
        if month > 12:
            month = 12

        # 月度波动系数（春节后低，春秋季高）
        month_factor = {
            1: 0.85, 2: 0.90, 3: 1.05, 4: 1.10,
            5: 1.15, 6: 1.10, 7: 0.95, 8: 0.90,
            9: 1.05, 10: 1.15, 11: 1.10, 12: 0.95
        }.get(month, 1.0)

        # 随机波动
        daily_count = max(0, int(base_daily_avg * month_factor * random.uniform(0.8, 1.2)))
        daily_counts.append(float(daily_count))

        if month not in monthly_totals:
            monthly_totals[month] = []
        monthly_totals[month].append(float(daily_count))

    daily_avg = sum(daily_counts) / len(daily_counts)
    monthly_distribution = calculate_monthly_distribution(daily_counts, monthly_totals)
    seasonal_factors = calculate_seasonal_factors(daily_counts, monthly_totals)

    surgery_stats = SurgeryStats(
        daily_avg=daily_avg,
        monthly_distribution=monthly_distribution,
        seasonal_factors=seasonal_factors
    )

    cssd_config = CssdConfig(
        sterilizer_count=sterilizer_count,
        service_time_avg=service_time_avg,
        service_time_std=5.0
    )

    return surgery_stats, cssd_config
