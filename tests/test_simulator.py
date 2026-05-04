"""
simulator.py 单元测试
测试M/M/c排队论仿真核心逻辑
"""

import pytest
import random
from src.models import SimulationParams
from src.simulator import (
    run_simulation,
    calculate_queue_statistics,
    calculate_prob_delay,
    set_random_seed,
    QueueEvent,
    SimulationEnvironment,
    SimulationParameterError,
)


class TestSimulationParams:
    """测试 SimulationParams 的利用率计算"""

    def test_utilization_rate_stable(self):
        """测试 lambda < c*mu 时利用率 ρ < 1（系统稳定）"""
        # λ=1.5, μ=1.0, c=2 → ρ = 1.5/(2*1.0) = 0.75 < 1
        params = SimulationParams(
            arrival_rate_lambda=1.5,
            service_rate_mu=1.0,
            num_servers_c=2,
            simulation_duration_days=1
        )
        assert params.utilization_rate == 0.75
        assert params.is_stable is True

    def test_utilization_rate_unstable(self):
        """测试 lambda > c*mu 时利用率 ρ > 1（系统过载）"""
        # λ=2.5, μ=1.0, c=2 → ρ = 2.5/(2*1.0) = 1.25 > 1
        params = SimulationParams(
            arrival_rate_lambda=2.5,
            service_rate_mu=1.0,
            num_servers_c=2,
            simulation_duration_days=1
        )
        assert params.utilization_rate == 1.25
        assert params.is_stable is False


class TestRunSimulation:
    """测试 run_simulation 函数"""

    def test_simulation_runs_without_error(self):
        """测试 M/M/c 仿真可运行（不报错）"""
        params = SimulationParams(
            arrival_rate_lambda=1.5,
            service_rate_mu=1.0,
            num_servers_c=2,
            simulation_duration_days=1
        )
        result = run_simulation(params, random_seed=42)

        assert "events" in result
        assert "queue_length_history" in result
        assert result["arrival_count"] >= 0
        assert result["completion_count"] >= 0

    def test_simulation_stable_system(self):
        """测试稳定系统（λ < c*μ）"""
        # λ=1.5, μ=1.0, c=2 → 稳定系统
        params = SimulationParams(
            arrival_rate_lambda=1.5,
            service_rate_mu=1.0,
            num_servers_c=2,
            simulation_duration_days=3
        )
        result = run_simulation(params, random_seed=42)

        # 稳定系统中，最终队列长度不应持续增长
        # 在有限时间内，完成数应该接近到达数
        # 允许一定差异因为仿真结束时的瞬态
        assert result["arrival_count"] > 0
        # 完成数应该接近到达数（差距在合理范围内）
        diff = abs(result["arrival_count"] - result["completion_count"])
        assert diff <= result["arrival_count"] * 0.3  # 差距不超过30%

    def test_simulation_unstable_system(self):
        """测试不稳定系统（λ > c*μ）会被验证器拒绝"""
        # λ=2.5, μ=1.0, c=2 → 不稳定系统 (ρ = 2.5/(2*1.0) = 1.25 >= 1)
        params = SimulationParams(
            arrival_rate_lambda=2.5,
            service_rate_mu=1.0,
            num_servers_c=2,
            simulation_duration_days=3
        )
        # 不稳定系统应该抛出 SimulationParameterError
        with pytest.raises(SimulationParameterError) as exc_info:
            run_simulation(params, random_seed=42)

        # 验证错误消息中包含利用率信息
        assert "ρ" in str(exc_info.value) or "utilization" in str(exc_info.value).lower()

    def test_simulation_reproducibility(self):
        """测试随机种子设置后结果可复现"""
        params = SimulationParams(
            arrival_rate_lambda=2.0,
            service_rate_mu=1.0,
            num_servers_c=3,
            simulation_duration_days=2
        )

        result1 = run_simulation(params, random_seed=12345)
        result2 = run_simulation(params, random_seed=12345)

        # 两次运行的到达数、完成数应该完全相同
        assert result1["arrival_count"] == result2["arrival_count"]
        assert result1["completion_count"] == result2["completion_count"]
        assert result1["final_queue_length"] == result2["final_queue_length"]

        # 事件序列应该相同
        assert len(result1["events"]) == len(result2["events"])
        for e1, e2 in zip(result1["events"], result2["events"]):
            assert e1.event_type == e2.event_type
            assert e1.timestamp == e2.timestamp
            assert e1.queue_length == e2.queue_length


class TestCalculateQueueStatistics:
    """测试 calculate_queue_statistics 函数"""

    def test_warmup_exclusion(self):
        """测试 calculate_queue_statistics 预热期排除正确"""
        # 创建模拟事件数据
        events = []

        # 预热期：0-60分钟
        for i in range(6):
            events.append(QueueEvent(
                event_type="service_start",
                timestamp=10.0 * i,  # 0, 10, 20, 30, 40, 50
                queue_length=5,
                wait_time=1.0
            ))
            # 添加对应的到达事件
            events.append(QueueEvent(
                event_type="arrival",
                timestamp=10.0 * i,
                queue_length=5
            ))

        # 稳态期：60-120分钟
        for i in range(6):
            events.append(QueueEvent(
                event_type="service_start",
                timestamp=60.0 + 10.0 * i,  # 60, 70, 80, 90, 100, 110
                queue_length=2,
                wait_time=0.5
            ))
            # 添加对应的到达事件
            events.append(QueueEvent(
                event_type="arrival",
                timestamp=60.0 + 10.0 * i,
                queue_length=2
            ))

        # 不指定预热期
        stats_no_warmup = calculate_queue_statistics(events, warmup_days=0)
        assert stats_no_warmup["avg_queue_length"] == 3.5  # (5*6 + 2*6)/12

        # 指定预热期60分钟（使用warmup_minutes直接设置）
        stats_with_warmup = calculate_queue_statistics(events, warmup_minutes=60.0)
        assert stats_with_warmup["avg_queue_length"] == 2.0  # (2*6)/6
        assert stats_with_warmup["total_arrivals"] == 6  # 稳态期的6个到达事件

    def test_empty_events(self):
        """测试空事件列表"""
        stats = calculate_queue_statistics([], warmup_days=0)
        assert stats["avg_queue_length"] == 0.0
        assert stats["max_queue_length"] == 0
        assert stats["percentile_95_queue"] == 0.0

    def test_all_same_queue_length(self):
        """测试所有事件队列长度相同的情况"""
        events = [
            QueueEvent(
                event_type="service_start",
                timestamp=10.0 * i,
                queue_length=3,
                wait_time=1.0
            )
            for i in range(10)
        ]
        stats = calculate_queue_statistics(events, warmup_days=0)
        assert stats["avg_queue_length"] == 3.0
        assert stats["max_queue_length"] == 3
        assert stats["percentile_95_queue"] == 3.0

    def test_percentile_calculation(self):
        """测试95分位数计算"""
        # 创建不同队列长度的序列
        events = [
            QueueEvent(
                event_type="service_start",
                timestamp=10.0 * i,
                queue_length=i,  # 0, 1, 2, 3, 4, 5, 6, 7, 8, 9
                wait_time=0.5
            )
            for i in range(10)
        ]
        stats = calculate_queue_statistics(events, warmup_days=0)
        # 95%分位：int(10 * 0.95) = int(9.5) = 9, sorted_lengths[9] = 9.0
        assert stats["percentile_95_queue"] == 9.0


class TestCalculateProbDelay:
    """测试 calculate_prob_delay 函数"""

    def test_no_delay(self):
        """测试无延误情况"""
        events = [
            QueueEvent(
                event_type="service_start",
                timestamp=10.0 * i,
                queue_length=0,
                wait_time=0.5  # 全部小于阈值
            )
            for i in range(10)
        ]
        prob = calculate_prob_delay(events, threshold_minutes=10.0)
        assert prob == 0.0

    def test_all_delayed(self):
        """测试全部延误情况"""
        events = [
            QueueEvent(
                event_type="service_start",
                timestamp=10.0 * i,
                queue_length=5,
                wait_time=15.0  # 全部大于阈值
            )
            for i in range(10)
        ]
        prob = calculate_prob_delay(events, threshold_minutes=10.0)
        assert prob == 1.0

    def test_partial_delay(self):
        """测试部分延误情况"""
        events = []
        for i in range(10):
            wait = 5.0 if i < 5 else 15.0  # 前5个不延误，后5个延误
            events.append(QueueEvent(
                event_type="service_start",
                timestamp=10.0 * i,
                queue_length=1,
                wait_time=wait
            ))
        prob = calculate_prob_delay(events, threshold_minutes=10.0)
        assert prob == 0.5

    def test_warmup_exclusion_in_prob_delay(self):
        """测试延误概率计算中预热期的排除"""
        events = []
        # 预热期：0-60分钟，延误
        for i in range(3):
            events.append(QueueEvent(
                event_type="service_start",
                timestamp=10.0 * i,
                queue_length=5,
                wait_time=15.0
            ))
        # 稳态期：60分钟后，不延误
        for i in range(5):
            events.append(QueueEvent(
                event_type="service_start",
                timestamp=60.0 + 10.0 * i,
                queue_length=1,
                wait_time=5.0
            ))

        # 不排除预热期
        prob_no_warmup = calculate_prob_delay(events, threshold_minutes=10.0, warmup_minutes=0.0)
        assert prob_no_warmup == 0.375  # 3/8

        # 排除预热期（60分钟）
        prob_with_warmup = calculate_prob_delay(events, threshold_minutes=10.0, warmup_minutes=60.0)
        assert prob_with_warmup == 0.0  # 0/5


class TestQueueEvent:
    """测试 QueueEvent 数据类"""

    def test_queue_event_creation(self):
        """测试 QueueEvent 创建"""
        event = QueueEvent(
            event_type="arrival",
            timestamp=10.5,
            queue_length=3,
            wait_time=0.0,
            service_time=0.0,
            server_id=None
        )
        assert event.event_type == "arrival"
        assert event.timestamp == 10.5
        assert event.queue_length == 3


class TestSetRandomSeed:
    """测试 set_random_seed 函数"""

    def test_seed_reproducibility(self):
        """测试种子设置后随机数可复现"""
        set_random_seed(999)

        val1_after_seed = random.random()

        set_random_seed(999)
        val2_after_seed = random.random()

        assert val1_after_seed == val2_after_seed
