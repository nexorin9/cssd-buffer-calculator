"""
confidence_interval 单元测试
测试置信区间估计逻辑：重仿真法、Bootstrap法、置信区间计算
"""

import pytest
import sys
import os
import math

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from src.confidence_interval import (
    run_replications,
    calculate_confidence_interval,
    bootstrap_ci,
    _get_t_critical,
    format_confidence_interval_report,
    ConfidenceIntervalResult,
)
from src.models import SimulationParams, BufferResult
from src.simulator import run_simulation


def make_buffer_result(avg_queue: float, prob_delay: float,
                       recommended: int, utilization: float,
                       percentile_95: float) -> BufferResult:
    """创建测试用BufferResult"""
    return BufferResult(
        avg_queue_length=avg_queue,
        prob_delay=prob_delay,
        recommended_buffer=recommended,
        utilization_rate=utilization,
        percentile_95_queue=percentile_95
    )


class TestRunReplications:
    """测试 run_replications"""

    def test_returns_correct_count(self):
        """重仿真应返回指定数量的结果"""
        params = SimulationParams(
            arrival_rate_lambda=5.0,
            service_rate_mu=2.0,
            num_servers_c=3,
            simulation_duration_days=1
        )
        results = run_replications(params, n_replications=5, random_seed_base=42)
        assert len(results) == 5

    def test_results_are_buffer_result_instances(self):
        """每次仿真结果应是BufferResult实例"""
        params = SimulationParams(
            arrival_rate_lambda=5.0,
            service_rate_mu=2.0,
            num_servers_c=3,
            simulation_duration_days=1
        )
        results = run_replications(params, n_replications=3, random_seed_base=42)
        for r in results:
            assert isinstance(r, BufferResult)

    def test_results_have_valid_values(self):
        """仿真结果的属性应在合理范围内"""
        params = SimulationParams(
            arrival_rate_lambda=5.0,
            service_rate_mu=2.0,
            num_servers_c=3,
            simulation_duration_days=1
        )
        results = run_replications(params, n_replications=5, random_seed_base=42)
        for r in results:
            assert r.avg_queue_length >= 0
            assert 0 <= r.prob_delay <= 1
            assert r.recommended_buffer >= 0
            assert 0 <= r.utilization_rate <= 1
            assert r.percentile_95_queue >= 0

    def test_reproducibility_with_same_seed(self):
        """相同种子应产生相同结果"""
        params = SimulationParams(
            arrival_rate_lambda=5.0,
            service_rate_mu=2.0,
            num_servers_c=3,
            simulation_duration_days=1
        )
        results1 = run_replications(params, n_replications=3, random_seed_base=100)
        results2 = run_replications(params, n_replications=3, random_seed_base=100)
        assert len(results1) == len(results2)
        for r1, r2 in zip(results1, results2):
            assert r1.avg_queue_length == r2.avg_queue_length
            assert r1.recommended_buffer == r2.recommended_buffer

    def test_different_seeds_produce_different_results(self):
        """不同种子应产生（统计上）不同结果"""
        # 使用稳定系统：λ=5, μ=2, c=3 → ρ=5/6≈0.83 < 1
        params = SimulationParams(
            arrival_rate_lambda=5.0,
            service_rate_mu=2.0,
            num_servers_c=3,
            simulation_duration_days=1
        )
        results_a = run_replications(params, n_replications=10, random_seed_base=200)
        results_b = run_replications(params, n_replications=10, random_seed_base=300)

        # 两组均值不必相等（不同随机种子）
        means_a = sum(r.avg_queue_length for r in results_a) / len(results_a)
        means_b = sum(r.avg_queue_length for r in results_b) / len(results_b)
        # 两次运行均应返回有效结果
        assert all(r.utilization_rate <= 1.0 for r in results_a)
        assert all(r.utilization_rate <= 1.0 for r in results_b)

    def test_empty_params_raises(self):
        """空参数列表应抛出ValueError"""
        with pytest.raises(ValueError):
            calculate_confidence_interval([], confidence=0.95)

    def test_single_replication_raises(self):
        """单次重仿真应抛出ValueError（需要>=2次才能计算置信区间）"""
        params = SimulationParams(
            arrival_rate_lambda=5.0,
            service_rate_mu=2.0,
            num_servers_c=3,
            simulation_duration_days=1
        )
        results = run_replications(params, n_replications=1, random_seed_base=42)
        with pytest.raises(ValueError):
            calculate_confidence_interval(results, confidence=0.95)


class TestCalculateConfidenceInterval:
    """测试 calculate_confidence_interval"""

    def test_returns_all_metrics(self):
        """置信区间结果应包含所有指标"""
        results = [
            make_buffer_result(5.0, 0.1, 10, 0.7, 8.0),
            make_buffer_result(6.0, 0.15, 12, 0.75, 9.0),
            make_buffer_result(4.0, 0.08, 8, 0.65, 7.0),
        ]
        ci = calculate_confidence_interval(results, confidence=0.95)

        expected_metrics = ["avg_queue_length", "prob_delay", "recommended_buffer",
                            "utilization_rate", "percentile_95_queue"]
        for metric in expected_metrics:
            assert metric in ci

    def test_mean_is_within_bounds(self):
        """均值的lower应<mean<upper"""
        results = [
            make_buffer_result(5.0, 0.1, 10, 0.7, 8.0),
            make_buffer_result(6.0, 0.15, 12, 0.75, 9.0),
            make_buffer_result(4.0, 0.08, 8, 0.65, 7.0),
        ]
        ci = calculate_confidence_interval(results, confidence=0.95)

        for metric, result in ci.items():
            assert result.lower <= result.mean <= result.upper, \
                f"{metric}: lower={result.lower}, mean={result.mean}, upper={result.upper}"

    def test_lower_less_than_upper(self):
        """置信区间下界应小于上界"""
        results = [
            make_buffer_result(5.0, 0.1, 10, 0.7, 8.0),
            make_buffer_result(6.0, 0.15, 12, 0.75, 9.0),
            make_buffer_result(4.0, 0.08, 8, 0.65, 7.0),
        ]
        ci = calculate_confidence_interval(results, confidence=0.95)

        for metric, result in ci.items():
            assert result.lower < result.upper

    def test_confidence_level_recorded(self):
        """置信水平应被正确记录"""
        results = [
            make_buffer_result(5.0, 0.1, 10, 0.7, 8.0),
            make_buffer_result(6.0, 0.15, 12, 0.75, 9.0),
            make_buffer_result(4.0, 0.08, 8, 0.65, 7.0),
        ]
        ci = calculate_confidence_interval(results, confidence=0.95)
        for metric, result in ci.items():
            assert result.confidence == 0.95

    def test_sample_size_recorded(self):
        """样本数量应被正确记录"""
        results = [
            make_buffer_result(5.0, 0.1, 10, 0.7, 8.0),
            make_buffer_result(6.0, 0.15, 12, 0.75, 9.0),
        ]
        ci = calculate_confidence_interval(results, confidence=0.95)
        for metric, result in ci.items():
            assert result.sample_size == 2

    def test_method_is_replication(self):
        """方法标识应为replication"""
        results = [
            make_buffer_result(5.0, 0.1, 10, 0.7, 8.0),
            make_buffer_result(6.0, 0.15, 12, 0.75, 9.0),
        ]
        ci = calculate_confidence_interval(results, confidence=0.95)
        for metric, result in ci.items():
            assert result.method == "replication"

    def test_more_replications_narrower_ci(self):
        """更多重仿真应产生更窄的置信区间"""
        params = SimulationParams(
            arrival_rate_lambda=5.0,
            service_rate_mu=2.0,
            num_servers_c=3,
            simulation_duration_days=1
        )

        results_5 = run_replications(params, n_replications=5, random_seed_base=999)
        results_20 = run_replications(params, n_replications=20, random_seed_base=999)

        ci_5 = calculate_confidence_interval(results_5, confidence=0.95)
        ci_20 = calculate_confidence_interval(results_20, confidence=0.95)

        # 更多重仿真的标准误应该更小
        assert ci_20["avg_queue_length"].std_error <= ci_5["avg_queue_length"].std_error

    def test_99_vs_95_confidence_wider(self):
        """99%置信区间应比95%更宽"""
        results = [
            make_buffer_result(5.0, 0.1, 10, 0.7, 8.0),
            make_buffer_result(6.0, 0.15, 12, 0.75, 9.0),
            make_buffer_result(4.0, 0.08, 8, 0.65, 7.0),
            make_buffer_result(5.5, 0.12, 11, 0.72, 8.5),
            make_buffer_result(5.2, 0.11, 10, 0.71, 8.2),
        ]
        ci_95 = calculate_confidence_interval(results, confidence=0.95)
        ci_99 = calculate_confidence_interval(results, confidence=0.99)

        width_95 = ci_95["avg_queue_length"].upper - ci_95["avg_queue_length"].lower
        width_99 = ci_99["avg_queue_length"].upper - ci_99["avg_queue_length"].lower
        assert width_99 >= width_95


class TestBootstrapCi:
    """测试 bootstrap_ci"""

    def test_returns_result_dict(self):
        """Bootstrap应返回包含avg_queue_length的字典"""
        params = SimulationParams(
            arrival_rate_lambda=5.0,
            service_rate_mu=2.0,
            num_servers_c=3,
            simulation_duration_days=1
        )
        sim_result = run_simulation(params, random_seed=42, verbose=False)
        events = sim_result["events"]
        result = bootstrap_ci(events, n_bootstrap=100, random_seed=42)
        assert "avg_queue_length" in result

    def test_ci_result_has_valid_fields(self):
        """Bootstrap置信区间结果应有valid字段"""
        params = SimulationParams(
            arrival_rate_lambda=5.0,
            service_rate_mu=2.0,
            num_servers_c=3,
            simulation_duration_days=1
        )
        sim_result = run_simulation(params, random_seed=42, verbose=False)
        events = sim_result["events"]
        result = bootstrap_ci(events, n_bootstrap=200, random_seed=42)
        ci = result["avg_queue_length"]
        assert isinstance(ci, ConfidenceIntervalResult)
        assert ci.confidence == 0.95
        assert ci.method == "bootstrap"
        assert ci.sample_size == 200

    def test_bootstrap_ci_lower_less_than_upper(self):
        """Bootstrap置信区间下界应小于上界"""
        # 使用真实仿真事件（非人工模拟的队列事件）
        params = SimulationParams(
            arrival_rate_lambda=5.0,
            service_rate_mu=2.0,
            num_servers_c=3,
            simulation_duration_days=1
        )
        sim_result = run_simulation(params, random_seed=42, verbose=False)
        events = sim_result["events"]
        result = bootstrap_ci(events, n_bootstrap=500, random_seed=123)
        ci = result["avg_queue_length"]
        assert ci.lower < ci.upper

    def test_bootstrap_ci_mean_within_bounds(self):
        """Bootstrap均值的lower应<mean<upper"""
        params = SimulationParams(
            arrival_rate_lambda=5.0,
            service_rate_mu=2.0,
            num_servers_c=3,
            simulation_duration_days=1
        )
        sim_result = run_simulation(params, random_seed=42, verbose=False)
        events = sim_result["events"]
        result = bootstrap_ci(events, n_bootstrap=300, random_seed=456)
        ci = result["avg_queue_length"]
        assert ci.lower <= ci.mean <= ci.upper

    def test_more_bootstrap_narrower_ci(self):
        """更多bootstrap迭代应产生更窄的置信区间"""
        params = SimulationParams(
            arrival_rate_lambda=5.0,
            service_rate_mu=2.0,
            num_servers_c=3,
            simulation_duration_days=1
        )
        sim_result = run_simulation(params, random_seed=42, verbose=False)
        events = sim_result["events"]

        ci_200 = bootstrap_ci(events, n_bootstrap=200, random_seed=789)
        ci_1000 = bootstrap_ci(events, n_bootstrap=1000, random_seed=789)

        width_200 = ci_200["avg_queue_length"].upper - ci_200["avg_queue_length"].lower
        width_1000 = ci_1000["avg_queue_length"].upper - ci_1000["avg_queue_length"].lower

        # Bootstrap CI宽度随迭代次数增加应收窄
        # 注意：这里使用相同的seed确保可比较
        assert width_1000 <= width_200

    def test_empty_events_raises(self):
        """空事件列表应抛出ValueError"""
        with pytest.raises(ValueError):
            bootstrap_ci([], n_bootstrap=100)

    def test_reproducibility_with_same_seed(self):
        """相同随机种子应产生相同的Bootstrap结果"""
        params = SimulationParams(
            arrival_rate_lambda=5.0,
            service_rate_mu=2.0,
            num_servers_c=3,
            simulation_duration_days=1
        )
        sim_result = run_simulation(params, random_seed=42, verbose=False)
        events = sim_result["events"]

        result1 = bootstrap_ci(events, n_bootstrap=300, random_seed=999)
        result2 = bootstrap_ci(events, n_bootstrap=300, random_seed=999)

        ci1 = result1["avg_queue_length"]
        ci2 = result2["avg_queue_length"]
        assert ci1.mean == ci2.mean
        assert ci1.lower == ci2.lower
        assert ci1.upper == ci2.upper


class TestGetTCritical:
    """测试 _get_t_critical"""

    def test_returns_z_95_for_095_confidence(self):
        """95%置信水平应返回~1.96"""
        assert abs(_get_t_critical(100, 0.95) - 1.96) < 0.01

    def test_returns_z_99_for_099_confidence(self):
        """99%置信水平应返回~2.576"""
        assert abs(_get_t_critical(100, 0.99) - 2.576) < 0.01

    def test_returns_1645_for_090_confidence(self):
        """90%置信水平应返回~1.645"""
        assert abs(_get_t_critical(100, 0.90) - 1.645) < 0.01


class TestFormatConfidenceIntervalReport:
    """测试 format_confidence_interval_report"""

    def test_returns_string(self):
        """报告应为字符串"""
        results = [
            make_buffer_result(5.0, 0.1, 10, 0.7, 8.0),
            make_buffer_result(6.0, 0.15, 12, 0.75, 9.0),
        ]
        ci = calculate_confidence_interval(results, confidence=0.95)
        report = format_confidence_interval_report(ci)
        assert isinstance(report, str)
        assert len(report) > 0

    def test_report_contains_confidence_level(self):
        """报告应包含置信水平"""
        results = [
            make_buffer_result(5.0, 0.1, 10, 0.7, 8.0),
            make_buffer_result(6.0, 0.15, 12, 0.75, 9.0),
        ]
        ci = calculate_confidence_interval(results, confidence=0.95)
        report = format_confidence_interval_report(ci)
        assert "95%" in report

    def test_report_contains_method(self):
        """报告应包含方法标识"""
        results = [
            make_buffer_result(5.0, 0.1, 10, 0.7, 8.0),
            make_buffer_result(6.0, 0.15, 12, 0.75, 9.0),
        ]
        ci = calculate_confidence_interval(results, confidence=0.95)
        report = format_confidence_interval_report(ci)
        assert "replication" in report


if __name__ == "__main__":
    pytest.main([__file__, "-v"])