"""
预热期和稳态检测模块
自动检测仿真预热期和稳态
"""

from typing import List, Tuple, Optional, TYPE_CHECKING

if TYPE_CHECKING:
    from src.simulator import QueueEvent


def detect_warmup_period(events: List["QueueEvent"], window_size: int = 10,
                         threshold: float = 0.05) -> int:
    """
    用移动均值检测预热期长度

    Args:
        events: 事件列表
        window_size: 移动窗口大小
        threshold: 变化阈值（当移动均值变化率小于此值时认为达到稳态）

    Returns:
        预热期长度（分钟）
    """
    if not events:
        return 0

    # 提取队列长度历史 (时间, 队列长度)
    queue_history = [(e.timestamp, e.queue_length) for e in events
                     if e.event_type in ("arrival", "service_start", "service_complete")]

    if len(queue_history) < window_size * 2:
        return 0

    timestamps = [h[0] for h in queue_history]
    queue_lengths = [h[1] for h in queue_history]

    # 计算移动均值
    moving_avgs = []
    for i in range(len(queue_lengths) - window_size + 1):
        window = queue_lengths[i:i + window_size]
        moving_avgs.append(sum(window) / window_size)

    if len(moving_avgs) < 2:
        return 0

    # 找到移动均值趋于稳定的点
    # 稳定条件：连续几个窗口的均值变化率都小于threshold
    stable_start = len(moving_avgs)
    for i in range(1, len(moving_avgs)):
        if moving_avgs[i - 1] > 0:
            change_rate = abs(moving_avgs[i] - moving_avgs[i - 1]) / moving_avgs[i - 1]
        else:
            change_rate = abs(moving_avgs[i] - moving_avgs[i - 1])

        if change_rate > threshold:
            stable_start = i + window_size - 1
        else:
            # 找到稳定区域
            break

    # 返回稳定开始的时间戳
    if stable_start < len(timestamps):
        return int(timestamps[stable_start])
    return int(timestamps[-1])


def is_steady_state(queue_lengths: List[int], window: int = 20,
                     cv_threshold: float = 0.1) -> bool:
    """
    检测是否进入稳态（使用变异系数）

    稳态条件：最近window个样本的变异系数(CV)小于阈值
    CV = 标准差 / 均值

    Args:
        queue_lengths: 队列长度样本列表
        window: 检测窗口大小
        cv_threshold: 变异系数阈值

    Returns:
        True if in steady state, False otherwise
    """
    if len(queue_lengths) < window:
        return False

    # 取最近的window个样本
    recent = queue_lengths[-window:]

    # 计算均值和标准差
    mean_val = sum(recent) / len(recent)

    if mean_val == 0:
        # 均值为0时，检查是否所有值都是0
        return all(v == 0 for v in recent)

    # 计算标准差
    variance = sum((v - mean_val) ** 2 for v in recent) / len(recent)
    std_val = variance ** 0.5

    # 计算变异系数
    cv = std_val / mean_val

    return cv < cv_threshold


def auto_warmup(events: List["QueueEvent"]) -> int:
    """
    自动推断最佳预热期

    综合使用多种检测方法：
    1. 移动均值稳定点
    2. 队列长度波动收窄

    Args:
        events: 事件列表

    Returns:
        推荐预热期（分钟）
    """
    if not events:
        return 0

    # 提取队列长度历史
    queue_history = [(e.timestamp, e.queue_length) for e in events
                     if e.event_type in ("arrival", "service_start", "service_complete")]

    if len(queue_history) < 30:
        return 0

    timestamps = [h[0] for h in queue_history]
    queue_lengths = [h[1] for h in queue_history]

    # 方法1：使用移动均值检测
    warmup_moving_avg = detect_warmup_period(events, window_size=10, threshold=0.05)

    # 方法2：使用稳态检测反推
    # 找到最后一个非稳态窗口的起始位置
    warmup_steady = 0
    window = 20
    for i in range(len(queue_lengths) - window):
        segment = queue_lengths[i:i + window]
        if not is_steady_state(segment, window=window, cv_threshold=0.1):
            warmup_steady = i

    if warmup_steady < len(timestamps):
        warmup_steady_minutes = int(timestamps[warmup_steady])
    else:
        warmup_steady_minutes = 0

    # 方法3：基于业务规则的简单估计（取总时长的前10%或最小50分钟）
    total_duration = timestamps[-1] - timestamps[0] if timestamps else 0
    warmup_rule = max(50, int(total_duration * 0.1))  # 至少50分钟或总时长的10%

    # 综合三种方法，取最大值作为推荐预热期
    recommended = max(warmup_moving_avg, warmup_steady_minutes, warmup_rule)

    # 确保预热期不超过总时长的50%
    max_warmup = int(total_duration * 0.5) if total_duration > 0 else recommended
    recommended = min(recommended, max_warmup)

    return recommended


def calculate_steady_state_stats(events: List["QueueEvent"], warmup_minutes: int) -> dict:
    """
    计算稳态统计（排除预热期后）

    Args:
        events: 事件列表
        warmup_minutes: 预热期（分钟）

    Returns:
        包含稳态统计信息的字典
    """
    # 过滤预热期后的事件
    post_warmup = [e for e in events if e.timestamp >= warmup_minutes]

    if not post_warmup:
        return {
            "is_steady_state": False,
            "mean_queue_length": 0.0,
            "std_queue_length": 0.0,
            "cv_queue_length": 0.0,
            "sample_count": 0
        }

    # 提取队列长度样本
    queue_lengths = [e.queue_length for e in post_warmup
                     if e.event_type in ("arrival", "service_start", "service_complete")]

    if not queue_lengths:
        return {
            "is_steady_state": False,
            "mean_queue_length": 0.0,
            "std_queue_length": 0.0,
            "cv_queue_length": 0.0,
            "sample_count": 0
        }

    mean_val = sum(queue_lengths) / len(queue_lengths)

    if mean_val > 0:
        variance = sum((v - mean_val) ** 2 for v in queue_lengths) / len(queue_lengths)
        std_val = variance ** 0.5
        cv = std_val / mean_val
    else:
        std_val = 0.0
        cv = 0.0

    # 使用较长的窗口检测是否真正进入稳态
    in_steady = is_steady_state(queue_lengths, window=min(50, len(queue_lengths)//4), cv_threshold=0.15)

    return {
        "is_steady_state": in_steady,
        "mean_queue_length": round(mean_val, 2),
        "std_queue_length": round(std_val, 2),
        "cv_queue_length": round(cv, 4),
        "sample_count": len(queue_lengths)
    }
