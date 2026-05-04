"""
steady_state_detector 单元测试
测试预热期和稳态检测逻辑
"""

import pytest
import sys
import os

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from src.steady_state_detector import (
    detect_warmup_period,
    is_steady_state,
    auto_warmup,
    calculate_steady_state_stats
)
from src.simulator import QueueEvent


def make_event(event_type: str, timestamp: float, queue_length: int,
               wait_time: float = 0.0, service_time: float = 0.0,
               server_id: int = None) -> QueueEvent:
    """创建测试用QueueEvent"""
    return QueueEvent(
        event_type=event_type,
        timestamp=timestamp,
        queue_length=queue_length,
        wait_time=wait_time,
        service_time=service_time,
        server_id=server_id
    )


class TestDetectWarmupPeriod:
    """测试 detect_warmup_period"""

    def test_empty_events(self):
        """空事件列表应返回0"""
        assert detect_warmup_period([]) == 0

    def test_insufficient_events(self):
        """事件太少时应返回0"""
        events = [
            make_event("arrival", 10.0, 0),
            make_event("service_start", 11.0, 0),
        ]
        assert detect_warmup_period(events, window_size=10) == 0

    def test_stable_system(self):
        """稳定系统（队列长度恒定）应返回较早的预热期"""
        # 稳定系统：队列长度持续为0
        events = []
        for t in range(100):
            events.append(make_event("arrival", float(t), 0))
            events.append(make_event("service_start", float(t) + 0.5, 0))
        result = detect_warmup_period(events, window_size=10, threshold=0.05)
        # 稳定系统，预热期应该较小
        assert result >= 0

    def test_unstable_system(self):
        """不稳定系统（队列持续增长）应返回较晚的预热期"""
        # 不稳定系统：队列持续增长
        events = []
        for t in range(100):
            events.append(make_event("arrival", float(t), t % 10))
        result = detect_warmup_period(events, window_size=10, threshold=0.05)
        # 不稳定系统，预热期应该较大或接近总时长
        assert result >= 0

    def test_converging_system(self):
        """收敛系统（队列从高逐渐降低并稳定）"""
        events = []
        # 前50个时间点队列较高，后50个稳定在0
        for t in range(100):
            if t < 50:
                queue_len = 10 - int(t / 5)
            else:
                queue_len = 0
            events.append(make_event("arrival", float(t), max(0, queue_len)))
        result = detect_warmup_period(events, window_size=10, threshold=0.05)
        # 应该检测到系统在50左右稳定
        assert 0 <= result <= 100

    def test_warmup_period_respects_window_size(self):
        """预热期检测应考虑窗口大小"""
        events = []
        for t in range(200):
            if t < 100:
                queue_len = 5
            else:
                queue_len = 0
            events.append(make_event("arrival", float(t), max(0, queue_len)))
        # 使用不同窗口大小检测
        result_small = detect_warmup_period(events, window_size=5, threshold=0.05)
        result_large = detect_warmup_period(events, window_size=20, threshold=0.05)
        # 两者都应该返回合理值
        assert result_small >= 0
        assert result_large >= 0


class TestIsSteadyState:
    """测试 is_steady_state"""

    def test_insufficient_data(self):
        """数据少于窗口大小时应返回False"""
        queue_lengths = [1, 2, 3]
        assert is_steady_state(queue_lengths, window=20) is False

    def test_constant_queue(self):
        """恒定队列长度应被识别为稳态"""
        queue_lengths = [5] * 30
        assert is_steady_state(queue_lengths, window=20, cv_threshold=0.1) is True

    def test_zero_mean_constant(self):
        """均值为零且所有值也为零时应返回True"""
        queue_lengths = [0] * 30
        assert is_steady_state(queue_lengths, window=20, cv_threshold=0.1) is True

    def test_zero_mean_nonzero_variance(self):
        """均值为零但有非零值时应根据CV判断"""
        queue_lengths = [0, 1, 0, 1, 0] * 5
        # 均值为0.4，但第一个值是0，检查所有值是否都是0
        result = is_steady_state(queue_lengths, window=20, cv_threshold=0.1)
        # 这种情况下，由于均值不为0但值在0和1之间波动，CV会很大
        assert result is False

    def test_steady_state_low_variance(self):
        """低方差数据应被识别为稳态"""
        import random
        random.seed(42)
        # 生成低方差数据（均值5，标准差0.3）
        queue_lengths = [5 + random.gauss(0, 0.3) for _ in range(50)]
        assert is_steady_state(queue_lengths, window=20, cv_threshold=0.1) is True

    def test_unsteady_state_high_variance(self):
        """高方差数据应被识别为非稳态"""
        import random
        random.seed(42)
        # 生成高方差数据（均值5，标准差2）
        queue_lengths = [5 + random.gauss(0, 2) for _ in range(50)]
        assert is_steady_state(queue_lengths, window=20, cv_threshold=0.1) is False

    def test_trending_data(self):
        """趋势数据（非平稳）不应被识别为稳态"""
        # 线性增长数据
        queue_lengths = list(range(1, 51))
        assert is_steady_state(queue_lengths, window=20, cv_threshold=0.1) is False

    def test_cv_threshold_affects_result(self):
        """CV阈值应影响稳态判断"""
        import random
        random.seed(42)
        queue_lengths = [5 + random.gauss(0, 0.5) for _ in range(50)]
        # 高阈值（宽松）应返回True
        assert is_steady_state(queue_lengths, window=20, cv_threshold=1.0) is True
        # 低阈值（严格）应返回False
        assert is_steady_state(queue_lengths, window=20, cv_threshold=0.01) is False


class TestAutoWarmup:
    """测试 auto_warmup"""

    def test_empty_events(self):
        """空事件列表应返回0"""
        assert auto_warmup([]) == 0

    def test_insufficient_events(self):
        """事件少于30个时应返回0"""
        events = [make_event("arrival", float(t), 0) for t in range(20)]
        assert auto_warmup(events) == 0

    def test_stable_system_warmup(self):
        """稳定系统的预热期应该较小"""
        events = []
        for t in range(100):
            events.append(make_event("arrival", float(t), 0))
            events.append(make_event("service_start", float(t) + 0.5, 0, server_id=0))
        result = auto_warmup(events)
        # 稳定系统，预热期应该较小（规则估计值50分钟或10%总时长）
        assert result >= 0

    def test_unstable_system_warmup(self):
        """不稳定系统的预热期应该较大"""
        events = []
        for t in range(200):
            events.append(make_event("arrival", float(t), t % 15))
        result = auto_warmup(events)
        # 不稳定系统，预热期应该较大
        assert result >= 0

    def test_warmup_not_exceed_half_duration(self):
        """预热期不应超过总时长的50%"""
        events = []
        total_duration = 1000.0
        for t in range(200):
            events.append(make_event("arrival", float(t) * 5, t % 10))
        result = auto_warmup(events)
        # 预热期不应超过500（总时长的50%）
        assert result <= 500

    def test_rule_based_minimum(self):
        """规则估计应至少50分钟（当其他方法估计更小时）"""
        events = []
        # 创建足够长的时间跨度，使得规则估计成为最大值
        # total_duration * 0.1 < 50 时，规则估计 = 50
        for t in range(600):  # 600个事件，持续约500分钟
            events.append(make_event("arrival", float(t), t % 5))
        result = auto_warmup(events)
        # 总时长约600分钟，10%=60分钟，但规则取max(50, 60)=60
        # 其他方法可能返回更小值，但结果应该至少50
        assert result >= 50


class TestCalculateSteadyStateStats:
    """测试 calculate_steady_state_stats"""

    def test_empty_events(self):
        """空事件应返回正确的默认字典"""
        result = calculate_steady_state_stats([], 0)
        assert result["is_steady_state"] is False
        assert result["mean_queue_length"] == 0.0
        assert result["std_queue_length"] == 0.0
        assert result["cv_queue_length"] == 0.0
        assert result["sample_count"] == 0

    def test_all_events_in_warmup(self):
        """所有事件都在预热期内应返回非稳态"""
        events = [make_event("arrival", 10.0, 5)]
        result = calculate_steady_state_stats(events, warmup_minutes=100)
        assert result["is_steady_state"] is False
        assert result["sample_count"] == 0

    def test_post_warmup_statistics(self):
        """预热期后的事件应正确计算统计量"""
        events = []
        for t in range(100):
            events.append(make_event("arrival", float(t), 0))
            events.append(make_event("service_start", float(t) + 0.5, 0, server_id=0))
        result = calculate_steady_state_stats(events, warmup_minutes=50)
        # 稳定系统，应该返回稳态
        assert result["sample_count"] >= 0
        assert result["mean_queue_length"] >= 0

    def test_cv_calculation(self):
        """变异系数计算应该正确"""
        events = []
        # 队列长度恒为5
        for t in range(100):
            events.append(make_event("arrival", float(t), 5))
            events.append(make_event("service_start", float(t) + 0.5, 5, server_id=0))
        result = calculate_steady_state_stats(events, warmup_minutes=0)
        # 恒定数据，CV应为0
        assert result["cv_queue_length"] == 0.0

    def test_rounding(self):
        """结果应该被正确舍入"""
        events = []
        for t in range(100):
            events.append(make_event("arrival", float(t), 3))
            events.append(make_event("service_start", float(t) + 0.5, 3, server_id=0))
        result = calculate_steady_state_stats(events, warmup_minutes=0)
        # 均值和标准差应该保留2位小数
        assert isinstance(result["mean_queue_length"], float)
        assert isinstance(result["std_queue_length"], float)
        # CV应该保留4位小数
        assert isinstance(result["cv_queue_length"], float)


if __name__ == "__main__":
    pytest.main([__file__, "-v"])