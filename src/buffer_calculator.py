"""
缓冲库存计算模块
基于仿真结果计算安全缓冲库存建议
"""

from typing import List, Dict, Optional, Tuple
from dataclasses import dataclass

from src.models import BufferResult, SimulationParams
from src.simulator import QueueEvent, calculate_queue_statistics


@dataclass
class StockRecommendation:
    """库存建议结果"""
    current_stock: int  # 当前库存
    recommended_buffer: int  # 建议缓冲库存
    is_sufficient: bool  # 是否充足
    shortage: int  # 缺口（当前不足时为正数）
    seasonal_factor: float  # 当前季节系数
    adjusted_recommendation: int  # 季节调整后的建议


@dataclass
class EmergencyThreshold:
    """应急阈值结果"""
    low_threshold: int  # 低预警阈值
    medium_threshold: int  # 中预警阈值
    high_threshold: int  # 高预警阈值
    description: str  # 阈值说明


def calculate_recommended_buffer(
    simulation_events: List[QueueEvent],
    service_time_avg: float,
    percentile: float = 0.95,
    warmup_days: float = 1.0
) -> Tuple[int, float]:
    """
    基于95%分位数队长计算建议库存

    Args:
        simulation_events: 仿真事件列表
        service_time_avg: 平均服务时间（分钟）
        percentile: 分位数（默认0.95）
        warmup_days: 预热期（天）

    Returns:
        (建议库存, 95%分位排队长度)
    """
    stats = calculate_queue_statistics(simulation_events, warmup_days=warmup_days)

    # 使用95%分位排队长度作为建议库存基准
    # 这是考虑到高峰时段需要的器械包数量
    base_buffer = int(stats["percentile_95_queue"])

    # 加上安全边际：至少保留一定数量的额外库存
    # 安全边际 = 服务时间_avg / 60 * 到达率（1小时内的潜在到达量）
    safety_margin = max(1, int(service_time_avg / 60 * 2))

    recommended = base_buffer + safety_margin

    return recommended, stats["percentile_95_queue"]


def calculate_utilization_rate(lambda_val: float, mu_val: float, c: int) -> float:
    """
    计算消毒锅利用率 ρ = λ / (c * μ)

    Args:
        lambda_val: 到达率 λ（每分钟到达的器械包数）
        mu_val: 服务率 μ（每分钟服务完成的器械包数）
        c: 服务台数量（消毒锅数量）

    Returns:
        利用率 ρ (0.0 - 1.0+)
    """
    if c <= 0:
        raise ValueError("服务台数量c必须>=1")
    if mu_val <= 0:
        raise ValueError("服务率μ必须>0")

    utilization = lambda_val / (c * mu_val)
    return utilization


def calculate_safe_stock(current_stock: int, recommended_buffer: int) -> Tuple[bool, int]:
    """
    判断当前库存是否充足

    Args:
        current_stock: 当前库存量
        recommended_buffer: 建议缓冲库存

    Returns:
        (是否充足, 缺口数量)
    """
    if current_stock >= recommended_buffer:
        return True, 0
    else:
        return False, recommended_buffer - current_stock


def generate_stock_recommendation(
    buffer_result: BufferResult,
    seasonal_factor: float = 1.0
) -> StockRecommendation:
    """
    结合季节系数生成库存建议

    Args:
        buffer_result: 缓冲库存计算结果
        seasonal_factor: 季节系数（>1表示高峰期，<1表示低谷期）

    Returns:
        库存建议结果
    """
    if seasonal_factor <= 0:
        raise ValueError("季节系数必须>0")

    # 季节调整后的建议库存
    adjusted = int(buffer_result.recommended_buffer * seasonal_factor)

    # 判断充足性（基于原始建议库存，非季节调整）
    is_sufficient, shortage = calculate_safe_stock(
        buffer_result.recommended_buffer,
        buffer_result.recommended_buffer  # 这里是与自己比较
    )

    return StockRecommendation(
        current_stock=buffer_result.recommended_buffer,
        recommended_buffer=buffer_result.recommended_buffer,
        is_sufficient=True,
        shortage=0,
        seasonal_factor=seasonal_factor,
        adjusted_recommendation=adjusted
    )


def generate_stock_recommendation_with_current(
    current_stock: int,
    recommended_buffer: int,
    seasonal_factor: float = 1.0
) -> StockRecommendation:
    """
    结合季节系数和当前库存生成库存建议

    Args:
        current_stock: 当前实际库存
        recommended_buffer: 建议缓冲库存
        seasonal_factor: 季节系数

    Returns:
        库存建议结果
    """
    if seasonal_factor <= 0:
        raise ValueError("季节系数必须>0")

    # 季节调整后的建议库存
    adjusted = int(recommended_buffer * seasonal_factor)

    # 判断充足性
    is_sufficient, shortage = calculate_safe_stock(current_stock, recommended_buffer)

    return StockRecommendation(
        current_stock=current_stock,
        recommended_buffer=recommended_buffer,
        is_sufficient=is_sufficient,
        shortage=shortage,
        seasonal_factor=seasonal_factor,
        adjusted_recommendation=adjusted
    )


def calculate_emergency_threshold(buffer_result: BufferResult) -> EmergencyThreshold:
    """
    计算应急阈值（库存耗尽预警线）

    基于建议库存和利用率计算不同级别的预警阈值：
    - 高预警：库存耗尽风险较高，需要立即补充
    - 中预警：库存偏低，需要关注
    - 低预警：库存处于警戒状态

    Args:
        buffer_result: 缓冲库存计算结果

    Returns:
        应急阈值结果
    """
    recommended = buffer_result.recommended_buffer
    utilization = buffer_result.utilization_rate

    if utilization >= 0.9:
        # 高利用率系统，阈值设置更保守
        low_threshold = int(recommended * 0.5)
        medium_threshold = int(recommended * 0.7)
        high_threshold = int(recommended * 0.85)
        description = "高利用率系统，预警阈值设置较保守"
    elif utilization >= 0.7:
        # 中等利用率
        low_threshold = int(recommended * 0.3)
        medium_threshold = int(recommended * 0.5)
        high_threshold = int(recommended * 0.7)
        description = "中等利用率系统，常规预警阈值"
    else:
        # 低利用率，较宽松
        low_threshold = int(recommended * 0.2)
        medium_threshold = int(recommended * 0.4)
        high_threshold = int(recommended * 0.6)
        description = "低利用率系统，可接受较长补货周期"

    return EmergencyThreshold(
        low_threshold=low_threshold,
        medium_threshold=medium_threshold,
        high_threshold=high_threshold,
        description=description
    )


def create_buffer_result_from_simulation(
    simulation_result: Dict,
    arrival_rate: float,
    service_rate: float,
    num_servers: int
) -> BufferResult:
    """
    从仿真结果创建BufferResult

    Args:
        simulation_result: run_simulation返回的字典
        arrival_rate: 到达率 λ
        service_rate: 服务率 μ
        num_servers: 服务台数量

    Returns:
        BufferResult对象
    """
    events = simulation_result["events"]
    stats = calculate_queue_statistics(events, warmup_days=1.0)

    # 计算延误概率（等待超过10分钟）
    from src.simulator import calculate_prob_delay
    prob_delay = calculate_prob_delay(events, threshold_minutes=10.0, warmup_minutes=24*60)

    # 计算利用率
    utilization = calculate_utilization_rate(arrival_rate, service_rate, num_servers)

    # 计算建议库存
    recommended, percentile_95 = calculate_recommended_buffer(
        events,
        service_time_avg=1.0/service_rate if service_rate > 0 else 60.0,
        percentile=0.95
    )

    return BufferResult(
        avg_queue_length=stats["avg_queue_length"],
        prob_delay=prob_delay,
        recommended_buffer=recommended,
        utilization_rate=utilization,
        percentile_95_queue=percentile_95
    )
