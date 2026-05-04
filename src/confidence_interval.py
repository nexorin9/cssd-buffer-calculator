"""
置信区间估计模块
为仿真结果添加置信区间估计，支持重仿真的解析解和Bootstrap法
"""

import random
import math
from typing import List, Dict, Tuple, Optional
from dataclasses import dataclass

from src.models import SimulationParams, BufferResult
from src.simulator import run_simulation, calculate_queue_statistics, calculate_prob_delay
from src.buffer_calculator import calculate_utilization_rate, calculate_recommended_buffer


@dataclass
class ConfidenceIntervalResult:
    """置信区间结果"""
    mean: float  # 均值
    lower: float  # 置信区间下界
    upper: float  # 置信区间上界
    confidence: float  # 置信水平
    std_error: float  # 标准误
    sample_size: int  # 样本数量
    method: str  # 计算方法："replication" 或 "bootstrap"


def run_replications(
    params: SimulationParams,
    n_replications: int = 30,
    random_seed_base: Optional[int] = None,
    verbose: bool = False
) -> List[BufferResult]:
    """
    多次运行仿真取结果列表（用于置信区间估计）

    Args:
        params: 仿真参数
        n_replications: 重仿真的次数（默认30次）
        random_seed_base: 随机种子基准（每次复制使用 base + i 作为种子）
        verbose: 是否输出进度信息

    Returns:
        BufferResult列表，每个元素是一次仿真的结果
    """
    results = []

    for i in range(n_replications):
        # 为每次重仿真设置不同的随机种子，确保可复现
        seed = (random_seed_base + i) if random_seed_base is not None else None

        # 运行仿真
        sim_result = run_simulation(params, random_seed=seed, verbose=False)

        # 从仿真结果提取关键指标
        events = sim_result["events"]
        stats = calculate_queue_statistics(events, warmup_days=1.0)

        # 计算延误概率
        prob_delay = calculate_prob_delay(events, threshold_minutes=10.0, warmup_minutes=24*60)

        # 计算利用率
        utilization = calculate_utilization_rate(
            params.arrival_rate_lambda,
            params.service_rate_mu,
            params.num_servers_c
        )

        # 计算建议库存
        recommended, percentile_95 = calculate_recommended_buffer(
            events,
            service_time_avg=1.0/params.service_rate_mu if params.service_rate_mu > 0 else 60.0,
            percentile=0.95
        )

        # 创建BufferResult
        buffer_result = BufferResult(
            avg_queue_length=stats["avg_queue_length"],
            prob_delay=prob_delay,
            recommended_buffer=recommended,
            utilization_rate=utilization,
            percentile_95_queue=percentile_95
        )

        results.append(buffer_result)

        if verbose:
            print(f"  完成第 {i+1}/{n_replications} 次仿真...")

    return results


def calculate_confidence_interval(
    results: List[BufferResult],
    confidence: float = 0.95
) -> Dict[str, ConfidenceIntervalResult]:
    """
    从多次仿真结果计算均值和置信区间

    Args:
        results: BufferResult列表（多次仿真的结果）
        confidence: 置信水平（默认0.95表示95%置信区间）

    Returns:
        包含各指标置信区间的字典
    """
    if not results:
        raise ValueError("仿真结果列表为空")

    n = len(results)
    if n < 2:
        raise ValueError("重仿真次数至少需要2次以上才能计算置信区间")

    # 计算各指标的均值和标准误
    metrics = ["avg_queue_length", "prob_delay", "recommended_buffer", "utilization_rate", "percentile_95_queue"]
    ci_results = {}

    # t分布临界值（用于小样本修正）
    # 近似：对于n>=30，t分布接近正态分布
    if n >= 30:
        z_critical = 1.96 if confidence == 0.95 else 2.576 if confidence == 0.99 else 1.645
    else:
        # 使用近似t临界值
        t_critical = _get_t_critical(n - 1, confidence)

    for metric in metrics:
        values = [getattr(r, metric) for r in results]

        # 计算均值
        mean = sum(values) / n

        # 计算标准差
        variance = sum((x - mean) ** 2 for x in values) / (n - 1)
        std_dev = math.sqrt(variance)

        # 计算标准误
        std_error = std_dev / math.sqrt(n)

        # 计算置信区间
        if n >= 30:
            margin = z_critical * std_error
        else:
            margin = t_critical * std_error

        ci_results[metric] = ConfidenceIntervalResult(
            mean=mean,
            lower=mean - margin,
            upper=mean + margin,
            confidence=confidence,
            std_error=std_error,
            sample_size=n,
            method="replication"
        )

    return ci_results


def bootstrap_ci(
    events: List,
    n_bootstrap: int = 1000,
    confidence: float = 0.95,
    random_seed: Optional[int] = None
) -> Dict[str, ConfidenceIntervalResult]:
    """
    使用Bootstrap法计算置信区间

    Args:
        events: 仿真事件列表（用于重采样）
        n_bootstrap: Bootstrap迭代次数（默认1000次）
        confidence: 置信水平（默认0.95）
        random_seed: 随机种子（确保可复现）

    Returns:
        包含各指标置信区间的字典
    """
    if not events:
        raise ValueError("事件列表为空")

    if random_seed is not None:
        random.seed(random_seed)

    # Bootstrap重采样
    n_events = len(events)
    queue_lengths_list = [100]  # 初始化列表存储每次采样的统计量

    for _ in range(n_bootstrap):
        # 有放回地随机采样
        sampled_indices = [random.randint(0, n_events - 1) for _ in range(n_events)]
        sampled_events = [events[i] for i in sampled_indices]

        # 计算这次采样的统计量（使用平均队长）
        stats = calculate_queue_statistics(sampled_events, warmup_days=0.0)
        queue_lengths_list.append(stats["avg_queue_length"])

    # 计算百分位数置信区间
    queue_lengths_list = queue_lengths_list[1:]  # 移除初始化的100

    alpha = 1 - confidence
    lower_percentile = (alpha / 2) * 100
    upper_percentile = (1 - alpha / 2) * 100

    sorted_lengths = sorted(queue_lengths_list)
    lower_idx = int(len(sorted_lengths) * lower_percentile / 100)
    upper_idx = int(len(sorted_lengths) * upper_percentile / 100)

    lower_idx = max(0, min(lower_idx, len(sorted_lengths) - 1))
    upper_idx = max(0, min(upper_idx, len(sorted_lengths) - 1))

    mean = sum(sorted_lengths) / len(sorted_lengths)

    # Bootstrap标准误
    std_error = math.sqrt(sum((x - mean) ** 2 for x in sorted_lengths) / len(sorted_lengths))

    return {
        "avg_queue_length": ConfidenceIntervalResult(
            mean=mean,
            lower=sorted_lengths[lower_idx],
            upper=sorted_lengths[upper_idx],
            confidence=confidence,
            std_error=std_error,
            sample_size=n_bootstrap,
            method="bootstrap"
        )
    }


def _get_t_critical(df: int, confidence: float) -> float:
    """
    获取t分布临界值（近似）

    Args:
        df: 自由度
        confidence: 置信水平

    Returns:
        t临界值（近似）
    """
    # 常用置信水平的z值作为近似
    z_95 = 1.96
    z_99 = 2.576

    if confidence >= 0.99:
        return z_99
    elif confidence >= 0.95:
        return z_95
    else:
        return 1.645


def format_confidence_interval_report(
    ci_results: Dict[str, ConfidenceIntervalResult],
    include_recommended: bool = True
) -> str:
    """
    格式化置信区间报告

    Args:
        ci_results: 置信区间结果字典
        include_recommended: 是否包含建议库存

    Returns:
        格式化的置信区间报告字符串
    """
    lines = []
    lines.append("【置信区间估计】")
    lines.append(f"  置信水平: {ci_results['avg_queue_length'].confidence:.0%}")
    lines.append(f"  样本量: {ci_results['avg_queue_length'].sample_size} 次仿真")
    lines.append(f"  计算方法: {ci_results['avg_queue_length'].method}")
    lines.append("")

    metric_names = {
        "avg_queue_length": "平均排队长度",
        "prob_delay": "延误概率",
        "recommended_buffer": "建议缓冲库存",
        "utilization_rate": "利用率",
        "percentile_95_queue": "95%分位排队"
    }

    for metric, ci in ci_results.items():
        name = metric_names.get(metric, metric)

        if metric == "prob_delay":
            lines.append(f"  {name}: {ci.mean:.2%} [{ci.lower:.2%} - {ci.upper:.2%}]")
        elif metric == "utilization_rate":
            lines.append(f"  {name}: {ci.mean:.2%} [{ci.lower:.2%} - {ci.upper:.2%}]")
        elif metric == "recommended_buffer":
            if include_recommended:
                lines.append(f"  {name}: {ci.mean:.1f} [{ci.lower:.1f} - {ci.upper:.1f}]")
        else:
            lines.append(f"  {name}: {ci.mean:.2f} [{ci.lower:.2f} - {ci.upper:.2f}]")

    return "\n".join(lines)
