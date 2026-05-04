"""
buffer_calculator.py 单元测试
测试缓冲库存计算逻辑
"""

import pytest
from src.buffer_calculator import (
    calculate_recommended_buffer,
    calculate_utilization_rate,
    calculate_safe_stock,
    generate_stock_recommendation,
    generate_stock_recommendation_with_current,
    calculate_emergency_threshold,
    StockRecommendation,
    EmergencyThreshold,
)
from src.models import BufferResult
from src.simulator import QueueEvent


class TestCalculateUtilizationRate:
    """测试 calculate_utilization_rate 函数"""

    def test_normal_case(self):
        """测试正常利用率计算: λ=10, μ=2, c=3 -> ρ=10/(3*2)=1.667"""
        result = calculate_utilization_rate(lambda_val=10.0, mu_val=2.0, c=3)
        assert abs(result - 1.6667) < 0.01

    def test_zero_utilization(self):
        """测试 λ=0 时利用率为0"""
        result = calculate_utilization_rate(lambda_val=0.0, mu_val=2.0, c=3)
        assert result == 0.0

    def test_full_utilization(self):
        """测试 λ=6, μ=2, c=3 -> ρ=6/(3*2)=1.0 (满载)"""
        result = calculate_utilization_rate(lambda_val=6.0, mu_val=2.0, c=3)
        assert result == 1.0

    def test_under_utilization(self):
        """测试低利用率: λ=3, μ=2, c=3 -> ρ=3/(3*2)=0.5"""
        result = calculate_utilization_rate(lambda_val=3.0, mu_val=2.0, c=3)
        assert result == 0.5

    def test_zero_servers_raises_error(self):
        """测试 c<=0 时抛出 ValueError"""
        with pytest.raises(ValueError, match="服务台数量c必须>=1"):
            calculate_utilization_rate(lambda_val=10.0, mu_val=2.0, c=0)

    def test_negative_mu_raises_error(self):
        """测试 μ<=0 时抛出 ValueError"""
        with pytest.raises(ValueError, match="服务率μ必须>0"):
            calculate_utilization_rate(lambda_val=10.0, mu_val=0.0, c=3)


class TestCalculateSafeStock:
    """测试 calculate_safe_stock 函数"""

    def test_sufficient_stock(self):
        """测试当前库存充足的情况"""
        is_sufficient, shortage = calculate_safe_stock(current_stock=100, recommended_buffer=80)
        assert is_sufficient is True
        assert shortage == 0

    def test_exact_sufficient_stock(self):
        """测试当前库存等于建议库存"""
        is_sufficient, shortage = calculate_safe_stock(current_stock=80, recommended_buffer=80)
        assert is_sufficient is True
        assert shortage == 0

    def test_insufficient_stock(self):
        """测试当前库存不足的情况"""
        is_sufficient, shortage = calculate_safe_stock(current_stock=50, recommended_buffer=80)
        assert is_sufficient is False
        assert shortage == 30

    def test_zero_current_stock(self):
        """测试当前库存为0的情况"""
        is_sufficient, shortage = calculate_safe_stock(current_stock=0, recommended_buffer=80)
        assert is_sufficient is False
        assert shortage == 80

    def test_zero_recommended(self):
        """测试建议库存为0的情况"""
        is_sufficient, shortage = calculate_safe_stock(current_stock=10, recommended_buffer=0)
        assert is_sufficient is True
        assert shortage == 0


class TestGenerateStockRecommendation:
    """测试 generate_stock_recommendation 函数"""

    def test_basic_recommendation(self):
        """测试基础库存建议生成"""
        buffer_result = BufferResult(
            avg_queue_length=5.0,
            prob_delay=0.1,
            recommended_buffer=80,
            utilization_rate=0.75,
            percentile_95_queue=70.0
        )
        result = generate_stock_recommendation(buffer_result, seasonal_factor=1.0)

        assert isinstance(result, StockRecommendation)
        assert result.seasonal_factor == 1.0
        assert result.adjusted_recommendation == 80  # 80 * 1.0

    def test_high_seasonal_factor(self):
        """测试高季节系数（高峰期）"""
        buffer_result = BufferResult(
            avg_queue_length=5.0,
            prob_delay=0.1,
            recommended_buffer=80,
            utilization_rate=0.75,
            percentile_95_queue=70.0
        )
        result = generate_stock_recommendation(buffer_result, seasonal_factor=1.5)

        assert result.adjusted_recommendation == 120  # 80 * 1.5
        assert result.seasonal_factor == 1.5

    def test_low_seasonal_factor(self):
        """测试低季节系数（低谷期）"""
        buffer_result = BufferResult(
            avg_queue_length=5.0,
            prob_delay=0.1,
            recommended_buffer=80,
            utilization_rate=0.75,
            percentile_95_queue=70.0
        )
        result = generate_stock_recommendation(buffer_result, seasonal_factor=0.8)

        assert result.adjusted_recommendation == 64  # 80 * 0.8
        assert result.seasonal_factor == 0.8

    def test_zero_seasonal_factor_raises_error(self):
        """测试季节系数为0时抛出 ValueError"""
        buffer_result = BufferResult(
            avg_queue_length=5.0,
            prob_delay=0.1,
            recommended_buffer=80,
            utilization_rate=0.75,
            percentile_95_queue=70.0
        )
        with pytest.raises(ValueError, match="季节系数必须>0"):
            generate_stock_recommendation(buffer_result, seasonal_factor=0.0)

    def test_negative_seasonal_factor_raises_error(self):
        """测试负季节系数时抛出 ValueError"""
        buffer_result = BufferResult(
            avg_queue_length=5.0,
            prob_delay=0.1,
            recommended_buffer=80,
            utilization_rate=0.75,
            percentile_95_queue=70.0
        )
        with pytest.raises(ValueError, match="季节系数必须>0"):
            generate_stock_recommendation(buffer_result, seasonal_factor=-0.5)


class TestGenerateStockRecommendationWithCurrent:
    """测试 generate_stock_recommendation_with_current 函数"""

    def test_sufficient_with_current_stock(self):
        """测试当前库存充足"""
        result = generate_stock_recommendation_with_current(
            current_stock=100,
            recommended_buffer=80,
            seasonal_factor=1.2
        )

        assert result.current_stock == 100
        assert result.recommended_buffer == 80
        assert result.adjusted_recommendation == 96  # 80 * 1.2
        assert result.is_sufficient is True
        assert result.shortage == 0

    def test_insufficient_with_current_stock(self):
        """测试当前库存不足"""
        result = generate_stock_recommendation_with_current(
            current_stock=50,
            recommended_buffer=80,
            seasonal_factor=1.0
        )

        assert result.is_sufficient is False
        assert result.shortage == 30

    def test_zero_seasonal_factor_raises_error(self):
        """测试季节系数为0时抛出 ValueError"""
        with pytest.raises(ValueError, match="季节系数必须>0"):
            generate_stock_recommendation_with_current(
                current_stock=100,
                recommended_buffer=80,
                seasonal_factor=0.0
            )


class TestCalculateEmergencyThreshold:
    """测试 calculate_emergency_threshold 函数"""

    def test_high_utilization_thresholds(self):
        """测试高利用率系统的阈值（≥0.9）"""
        buffer_result = BufferResult(
            avg_queue_length=10.0,
            prob_delay=0.3,
            recommended_buffer=100,
            utilization_rate=0.95,
            percentile_95_queue=90.0
        )
        threshold = calculate_emergency_threshold(buffer_result)

        assert isinstance(threshold, EmergencyThreshold)
        assert threshold.low_threshold == 50   # 100 * 0.5
        assert threshold.medium_threshold == 70  # 100 * 0.7
        assert threshold.high_threshold == 85   # 100 * 0.85
        assert "高利用率" in threshold.description

    def test_medium_utilization_thresholds(self):
        """测试中等利用率系统的阈值（0.7-0.9）"""
        buffer_result = BufferResult(
            avg_queue_length=5.0,
            prob_delay=0.1,
            recommended_buffer=100,
            utilization_rate=0.8,
            percentile_95_queue=70.0
        )
        threshold = calculate_emergency_threshold(buffer_result)

        assert threshold.low_threshold == 30   # 100 * 0.3
        assert threshold.medium_threshold == 50  # 100 * 0.5
        assert threshold.high_threshold == 70   # 100 * 0.7
        assert "中等利用率" in threshold.description

    def test_low_utilization_thresholds(self):
        """测试低利用率系统的阈值（<0.7）"""
        buffer_result = BufferResult(
            avg_queue_length=2.0,
            prob_delay=0.05,
            recommended_buffer=100,
            utilization_rate=0.5,
            percentile_95_queue=50.0
        )
        threshold = calculate_emergency_threshold(buffer_result)

        assert threshold.low_threshold == 20   # 100 * 0.2
        assert threshold.medium_threshold == 40  # 100 * 0.4
        assert threshold.high_threshold == 60   # 100 * 0.6
        assert "低利用率" in threshold.description


class TestCalculateRecommendedBuffer:
    """测试 calculate_recommended_buffer 函数"""

    def test_with_mock_events(self):
        """测试基于模拟事件的建议库存计算"""
        # 创建模拟事件：95%分位队列长度约为10
        events = []
        for i in range(100):
            # 模拟service_start事件，队列长度为i的10%
            if i < 10:
                queue_len = 5
            elif i < 50:
                queue_len = 10
            else:
                queue_len = 15

            events.append(QueueEvent(
                event_type="service_start",
                timestamp=float(i) * 60,  # 每小时一个事件
                queue_length=queue_len,
                wait_time=0.0,
                service_time=30.0,
                server_id=0
            ))

        recommended, percentile_95 = calculate_recommended_buffer(
            simulation_events=events,
            service_time_avg=30.0,
            percentile=0.95,
            warmup_days=0.0
        )

        # 95%分位队列长度应为15
        assert percentile_95 == 15.0
        # 建议库存 = 15 + 安全边际
        # 安全边际 = max(1, int(30/60 * 2)) = max(1, 1) = 1
        assert recommended == 16  # 15 + 1

    def test_empty_events(self):
        """测试空事件列表"""
        recommended, percentile_95 = calculate_recommended_buffer(
            simulation_events=[],
            service_time_avg=30.0,
            percentile=0.95,
            warmup_days=1.0
        )

        # 空事件应返回0
        assert recommended == 1  # 0 + 安全边际1
        assert percentile_95 == 0.0


class TestIntegration:
    """测试整体集成功能"""

    def test_full_workflow(self):
        """测试完整工作流：计算利用率 -> 判断库存安全 -> 生成建议"""
        # 步骤1：计算利用率
        utilization = calculate_utilization_rate(lambda_val=10.0, mu_val=2.0, c=3)
        assert utilization > 1.0  # 系统过载

        # 步骤2：判断库存安全
        is_sufficient, shortage = calculate_safe_stock(current_stock=100, recommended_buffer=150)
        assert is_sufficient is False
        assert shortage == 50

        # 步骤3：生成带当前库存的建议
        result = generate_stock_recommendation_with_current(
            current_stock=100,
            recommended_buffer=150,
            seasonal_factor=1.2
        )
        assert result.adjusted_recommendation == 180  # 150 * 1.2
        assert result.shortage == 50

        # 步骤4：计算应急阈值（使用有效利用率值）
        buffer_result = BufferResult(
            avg_queue_length=12.0,
            prob_delay=0.25,
            recommended_buffer=150,
            utilization_rate=0.85,  # 使用有效值，真实场景中由仿真计算得出
            percentile_95_queue=130.0
        )
        threshold = calculate_emergency_threshold(buffer_result)
        assert threshold.high_threshold > threshold.medium_threshold > threshold.low_threshold
