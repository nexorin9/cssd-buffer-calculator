"""
test_models.py - 单元测试：数据模型验证逻辑
"""

import pytest
import sys
import os

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'src'))

from models import (
    SurgeryStats,
    CssdConfig,
    SimulationParams,
    BufferResult,
    ValidationError
)


class TestSurgeryStats:
    """测试 SurgeryStats 构造和验证"""

    def test_valid_construction(self):
        """测试有效构造"""
        stats = SurgeryStats(daily_avg=20.0)
        assert stats.daily_avg == 20.0
        assert stats.monthly_distribution == {}
        assert stats.seasonal_factors == {}

    def test_valid_with_distribution(self):
        """测试带分布系数的构造"""
        monthly = {1: 1.2, 6: 1.5, 12: 0.8}
        seasonal = {1: 1.1, 6: 1.3}
        stats = SurgeryStats(daily_avg=15.0, monthly_distribution=monthly, seasonal_factors=seasonal)
        assert stats.monthly_distribution == monthly
        assert stats.seasonal_factors == seasonal

    def test_daily_avg_zero_raises(self):
        """测试日均手术量为0时抛出异常"""
        with pytest.raises(ValidationError, match="日均手术量必须大于0"):
            SurgeryStats(daily_avg=0)

    def test_daily_avg_negative_raises(self):
        """测试日均手术量为负数时抛出异常"""
        with pytest.raises(ValidationError, match="日均手术量必须大于0"):
            SurgeryStats(daily_avg=-5.0)

    def test_get_monthly_factor_default(self):
        """测试获取默认月度系数"""
        stats = SurgeryStats(daily_avg=10.0)
        assert stats.get_monthly_factor(5) == 1.0

    def test_get_monthly_factor_custom(self):
        """测试获取自定义月度系数"""
        stats = SurgeryStats(daily_avg=10.0, monthly_distribution={3: 1.5})
        assert stats.get_monthly_factor(3) == 1.5
        assert stats.get_monthly_factor(7) == 1.0

    def test_get_seasonal_factor_default(self):
        """测试获取默认季节系数"""
        stats = SurgeryStats(daily_avg=10.0)
        assert stats.get_seasonal_factor(8) == 1.0

    def test_get_seasonal_factor_custom(self):
        """测试获取自定义季节系数"""
        stats = SurgeryStats(daily_avg=10.0, seasonal_factors={2: 0.9})
        assert stats.get_seasonal_factor(2) == 0.9
        assert stats.get_seasonal_factor(9) == 1.0


class TestCssdConfig:
    """测试 CssdConfig 构造和验证（锅数>=1等）"""

    def test_valid_construction(self):
        """测试有效构造"""
        config = CssdConfig(sterilizer_count=3, service_time_avg=30.0)
        assert config.sterilizer_count == 3
        assert config.service_time_avg == 30.0
        assert config.service_time_std == 5.0  # 默认值

    def test_valid_with_std(self):
        """测试带标准差的构造"""
        config = CssdConfig(sterilizer_count=2, service_time_avg=45.0, service_time_std=10.0)
        assert config.service_time_std == 10.0

    def test_sterilizer_count_zero_raises(self):
        """测试锅数为0时抛出异常"""
        with pytest.raises(ValidationError, match="消毒锅数量必须>=1"):
            CssdConfig(sterilizer_count=0, service_time_avg=30.0)

    def test_sterilizer_count_negative_raises(self):
        """测试锅数为负数时抛出异常"""
        with pytest.raises(ValidationError, match="消毒锅数量必须>=1"):
            CssdConfig(sterilizer_count=-1, service_time_avg=30.0)

    def test_service_time_avg_zero_raises(self):
        """测试平均服务时间为0时抛出异常"""
        with pytest.raises(ValidationError, match="平均服务时间必须>0"):
            CssdConfig(sterilizer_count=3, service_time_avg=0)

    def test_service_time_avg_negative_raises(self):
        """测试平均服务时间为负数时抛出异常"""
        with pytest.raises(ValidationError, match="平均服务时间必须>0"):
            CssdConfig(sterilizer_count=3, service_time_avg=-10.0)

    def test_service_time_std_negative_raises(self):
        """测试服务时间标准差为负数时抛出异常"""
        with pytest.raises(ValidationError, match="服务时间标准差必须>=0"):
            CssdConfig(sterilizer_count=3, service_time_avg=30.0, service_time_std=-1.0)

    def test_service_rate_calculation(self):
        """测试服务率计算 μ = 1 / service_time_avg"""
        config = CssdConfig(sterilizer_count=3, service_time_avg=30.0)
        assert config.service_rate == pytest.approx(1.0 / 30.0)

    def test_service_rate_with_small_value(self):
        """测试服务率计算（服务时间极小）"""
        config = CssdConfig(sterilizer_count=3, service_time_avg=0.001)
        assert config.service_rate == pytest.approx(1000.0)


class TestSimulationParams:
    """测试 SimulationParams 参数边界（lambda>0、c>=1）"""

    def test_valid_construction(self):
        """测试有效构造"""
        params = SimulationParams(
            arrival_rate_lambda=10.0,
            service_rate_mu=2.0,
            num_servers_c=3,
            simulation_duration_days=30
        )
        assert params.arrival_rate_lambda == 10.0
        assert params.service_rate_mu == 2.0
        assert params.num_servers_c == 3
        assert params.simulation_duration_days == 30

    def test_lambda_zero_raises(self):
        """测试到达率λ为0时抛出异常"""
        with pytest.raises(ValidationError, match="到达率λ必须>0"):
            SimulationParams(arrival_rate_lambda=0, service_rate_mu=2.0, num_servers_c=3, simulation_duration_days=30)

    def test_lambda_negative_raises(self):
        """测试到达率λ为负数时抛出异常"""
        with pytest.raises(ValidationError, match="到达率λ必须>0"):
            SimulationParams(arrival_rate_lambda=-1.0, service_rate_mu=2.0, num_servers_c=3, simulation_duration_days=30)

    def test_mu_zero_raises(self):
        """测试服务率μ为0时抛出异常"""
        with pytest.raises(ValidationError, match="服务率μ必须>0"):
            SimulationParams(arrival_rate_lambda=10.0, service_rate_mu=0, num_servers_c=3, simulation_duration_days=30)

    def test_mu_negative_raises(self):
        """测试服务率μ为负数时抛出异常"""
        with pytest.raises(ValidationError, match="服务率μ必须>0"):
            SimulationParams(arrival_rate_lambda=10.0, service_rate_mu=-2.0, num_servers_c=3, simulation_duration_days=30)

    def test_num_servers_zero_raises(self):
        """测试服务台数量c为0时抛出异常"""
        with pytest.raises(ValidationError, match="服务台数量c必须>=1"):
            SimulationParams(arrival_rate_lambda=10.0, service_rate_mu=2.0, num_servers_c=0, simulation_duration_days=30)

    def test_num_servers_negative_raises(self):
        """测试服务台数量c为负数时抛出异常"""
        with pytest.raises(ValidationError, match="服务台数量c必须>=1"):
            SimulationParams(arrival_rate_lambda=10.0, service_rate_mu=2.0, num_servers_c=-1, simulation_duration_days=30)

    def test_duration_zero_raises(self):
        """测试仿真时长为0时抛出异常"""
        with pytest.raises(ValidationError, match="仿真时长必须>0"):
            SimulationParams(arrival_rate_lambda=10.0, service_rate_mu=2.0, num_servers_c=3, simulation_duration_days=0)

    def test_duration_negative_raises(self):
        """测试仿真时长为负数时抛出异常"""
        with pytest.raises(ValidationError, match="仿真时长必须>0"):
            SimulationParams(arrival_rate_lambda=10.0, service_rate_mu=2.0, num_servers_c=3, simulation_duration_days=-5)

    def test_utilization_rate_calculation(self):
        """测试利用率计算 ρ = λ / (c * μ)"""
        params = SimulationParams(arrival_rate_lambda=10.0, service_rate_mu=2.0, num_servers_c=3, simulation_duration_days=30)
        assert params.utilization_rate == pytest.approx(10.0 / (3 * 2.0))

    def test_is_stable_true(self):
        """测试系统稳定判断（ρ < 1）"""
        params = SimulationParams(arrival_rate_lambda=10.0, service_rate_mu=2.0, num_servers_c=6, simulation_duration_days=30)
        assert params.is_stable is True

    def test_is_stable_false(self):
        """测试系统不稳定判断（ρ >= 1）"""
        params = SimulationParams(arrival_rate_lambda=10.0, service_rate_mu=2.0, num_servers_c=5, simulation_duration_days=30)
        assert params.is_stable is False

    def test_traffic_intensity(self):
        """测试业务强度计算 a = λ / μ"""
        params = SimulationParams(arrival_rate_lambda=10.0, service_rate_mu=2.0, num_servers_c=3, simulation_duration_days=30)
        assert params.traffic_intensity == pytest.approx(10.0 / 2.0)


class TestBufferResult:
    """测试 BufferResult 属性完整性"""

    def test_valid_construction(self):
        """测试有效构造"""
        result = BufferResult(
            avg_queue_length=5.5,
            prob_delay=0.15,
            recommended_buffer=20,
            utilization_rate=0.75,
            percentile_95_queue=15.0
        )
        assert result.avg_queue_length == 5.5
        assert result.prob_delay == 0.15
        assert result.recommended_buffer == 20
        assert result.utilization_rate == 0.75
        assert result.percentile_95_queue == 15.0

    def test_utilization_rate_zero_raises(self):
        """测试利用率为负数时抛出异常"""
        with pytest.raises(ValidationError, match="利用率必须在0到1之间"):
            BufferResult(avg_queue_length=5.5, prob_delay=0.15, recommended_buffer=20, utilization_rate=-0.1, percentile_95_queue=15.0)

    def test_utilization_rate_above_one_raises(self):
        """测试利用率大于1时抛出异常"""
        with pytest.raises(ValidationError, match="利用率必须在0到1之间"):
            BufferResult(avg_queue_length=5.5, prob_delay=0.15, recommended_buffer=20, utilization_rate=1.5, percentile_95_queue=15.0)

    def test_recommended_buffer_negative_raises(self):
        """测试建议库存为负数时抛出异常"""
        with pytest.raises(ValidationError, match="建议库存不能为负"):
            BufferResult(avg_queue_length=5.5, prob_delay=0.15, recommended_buffer=-5, utilization_rate=0.5, percentile_95_queue=15.0)

    def test_risk_level_safe(self):
        """测试风险等级-安全（利用率<0.7）"""
        result = BufferResult(avg_queue_length=3.0, prob_delay=0.05, recommended_buffer=10, utilization_rate=0.6, percentile_95_queue=8.0)
        assert result.risk_level == "安全"

    def test_risk_level_attention(self):
        """测试风险等级-注意（0.7<=利用率<0.85）"""
        result = BufferResult(avg_queue_length=5.0, prob_delay=0.10, recommended_buffer=15, utilization_rate=0.75, percentile_95_queue=12.0)
        assert result.risk_level == "注意"

    def test_risk_level_danger(self):
        """测试风险等级-危险（利用率>=0.85）"""
        result = BufferResult(avg_queue_length=10.0, prob_delay=0.25, recommended_buffer=30, utilization_rate=0.9, percentile_95_queue=25.0)
        assert result.risk_level == "危险"

    def test_to_dict(self):
        """测试转换为字典格式"""
        result = BufferResult(avg_queue_length=5.5, prob_delay=0.15, recommended_buffer=20, utilization_rate=0.75, percentile_95_queue=15.0)
        d = result.to_dict()
        assert d["avg_queue_length"] == 5.5
        assert d["prob_delay"] == 0.15
        assert d["recommended_buffer"] == 20
        assert d["utilization_rate"] == 0.75
        assert d["percentile_95_queue"] == 15.0
        assert d["risk_level"] == "注意"

    def test_to_dict_rounds_values(self):
        """测试to_dict数值保留正确小数位数"""
        # 使用明确不会受浮点精度影响的值
        result = BufferResult(avg_queue_length=5.551, prob_delay=0.15551, recommended_buffer=20, utilization_rate=0.7551, percentile_95_queue=15.551)
        d = result.to_dict()
        assert d["avg_queue_length"] == 5.55
        assert d["prob_delay"] == 0.1555
        assert d["utilization_rate"] == 0.7551
        assert d["percentile_95_queue"] == 15.55


class TestValidationError:
    """测试 ValidationError 异常类"""

    def test_is_exception(self):
        """测试 ValidationError 是 Exception 的子类"""
        assert issubclass(ValidationError, Exception)

    def test_raise_and_catch(self):
        """测试可以抛出和捕获 ValidationError"""
        with pytest.raises(ValidationError):
            raise ValidationError("测试错误")
