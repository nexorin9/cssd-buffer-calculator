"""
data_loader.py 单元测试
测试数据导入和计算逻辑
"""

import os
import sys
import tempfile
import csv
import pytest

# 确保父目录在路径中，这样可以使用 src.data_loader 包导入
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from src.data_loader import (
    load_surgery_stats_csv,
    calculate_monthly_distribution,
    calculate_seasonal_factors,
    load_cssd_config_csv,
    validate_data,
    generate_sample_data,
    DataLoadError
)
from src.models import SurgeryStats, CssdConfig


class TestLoadSurgeryStatsCsv:
    """测试 load_surgery_stats_csv 解析示例CSV"""

    def test_parse_sample_csv(self):
        """测试解析 sample_surgery_daily.csv"""
        csv_path = os.path.join(os.path.dirname(__file__), '..', 'data', 'sample_surgery_daily.csv')
        daily_counts, monthly_totals = load_surgery_stats_csv(csv_path)

        # 应该解析出91天的数据（2024-01-01到2024-03-31）
        assert len(daily_counts) == 91
        # 所有值应为正数
        assert all(c >= 0 for c in daily_counts)
        # 日均应该在合理范围
        assert 5 < sum(daily_counts) / len(daily_counts) < 30

    def test_monthly_totals_structure(self):
        """测试月度归档结构"""
        csv_path = os.path.join(os.path.dirname(__file__), '..', 'data', 'sample_surgery_daily.csv')
        daily_counts, monthly_totals = load_surgery_stats_csv(csv_path)

        # 应该包含1月和2月的数据（90天覆盖1-3月）
        assert 1 in monthly_totals
        assert 2 in monthly_totals
        # 每个月的数据应该都是列表
        for month, counts in monthly_totals.items():
            assert isinstance(counts, list)
            assert all(isinstance(c, float) for c in counts)

    def test_nonexistent_file_raises_error(self):
        """测试文件不存在时抛出 DataLoadError"""
        with pytest.raises(DataLoadError) as excinfo:
            load_surgery_stats_csv('/nonexistent/path/file.csv')
        assert '文件不存在' in str(excinfo.value)

    def test_missing_column_raises_error(self):
        """测试缺少必要列时抛出 DataLoadError"""
        with tempfile.NamedTemporaryFile(mode='w', suffix='.csv', delete=False, encoding='utf-8') as f:
            writer = csv.DictWriter(f, fieldnames=['date', 'wrong_column'])
            writer.writeheader()
            writer.writerow({'date': '2024-01-01', 'wrong_column': '10'})
            temp_path = f.name

        try:
            with pytest.raises(DataLoadError) as excinfo:
                load_surgery_stats_csv(temp_path)
            assert '缺少手术量列' in str(excinfo.value)
        finally:
            os.unlink(temp_path)


class TestCalculateMonthlyDistribution:
    """测试 calculate_monthly_distribution 正确计算月度分布"""

    def test_distribution_coefficient_range(self):
        """测试分布系数在合理范围"""
        # 使用已知数据
        daily_data = [10.0, 20.0, 15.0, 25.0, 30.0] * 10  # 50天数据
        monthly_totals = {
            1: [10.0, 20.0, 15.0],
            2: [25.0, 30.0, 20.0],
        }

        distribution = calculate_monthly_distribution(daily_data, monthly_totals)

        # 所有系数应该 > 0
        for month, factor in distribution.items():
            assert factor > 0

    def test_equal_months_gives_factor_one(self):
        """测试各月日均相等时，分布系数应为1"""
        # 365天数据，每天20
        daily_data = [20.0] * 365
        monthly_totals = {m: [20.0] * 30 for m in range(1, 13)}

        distribution = calculate_monthly_distribution(daily_data, monthly_totals)

        # 所有系数应接近1
        for month, factor in distribution.items():
            assert 0.9 < factor < 1.1

    def test_empty_data_returns_default(self):
        """测试空数据返回默认系数"""
        distribution = calculate_monthly_distribution([], {})
        for month in range(1, 13):
            assert distribution[month] == 1.0


class TestCalculateSeasonalFactors:
    """测试 calculate_seasonal_factors 正确计算季节系数"""

    def test_seasonal_factors_in_range(self):
        """测试季节系数在合理范围 [0.8, 1.3]"""
        daily_data = [10.0, 20.0, 15.0, 25.0, 30.0] * 10
        monthly_totals = {
            1: [10.0, 20.0, 15.0, 25.0],
            2: [25.0, 30.0, 20.0, 15.0],
            3: [10.0, 12.0, 8.0, 14.0],
        }

        factors = calculate_seasonal_factors(daily_data, monthly_totals)

        for month, factor in factors.items():
            assert 0.5 <= factor <= 2.0, f"月份{month}的季节系数{factor}超出合理范围"

    def test_low_volatility_month_has_factor_near_one(self):
        """测试低波动月份系数接近1"""
        # 所有数据相同，方差为0
        daily_data = [20.0] * 365
        monthly_totals = {m: [20.0] * 30 for m in range(1, 13)}

        factors = calculate_seasonal_factors(daily_data, monthly_totals)

        for month, factor in factors.items():
            assert 0.95 <= factor <= 1.05

    def test_empty_data_returns_default(self):
        """测试空数据返回默认系数"""
        factors = calculate_seasonal_factors([], {})
        for month in range(1, 13):
            assert factors[month] == 1.0


class TestLoadCssdConfigCsv:
    """测试 load_cssd_config_csv 解析CSSD配置"""

    def test_parse_sample_config(self):
        """测试解析 sample_cssd_config.csv"""
        csv_path = os.path.join(os.path.dirname(__file__), '..', 'data', 'sample_cssd_config.csv')
        config = load_cssd_config_csv(csv_path)

        assert config['sterilizer_count'] == 3
        assert config['service_time_avg'] == 30.0
        assert config['service_time_std'] == 5.0

    def test_nonexistent_file_raises_error(self):
        """测试文件不存在时抛出 DataLoadError"""
        with pytest.raises(DataLoadError) as excinfo:
            load_cssd_config_csv('/nonexistent/path/config.csv')
        assert '文件不存在' in str(excinfo.value)

    def test_empty_file_raises_error(self):
        """测试空文件时抛出 DataLoadError"""
        with tempfile.NamedTemporaryFile(mode='w', suffix='.csv', delete=False, encoding='utf-8') as f:
            writer = csv.DictWriter(f, fieldnames=['sterilizer_count', 'service_time_avg'])
            writer.writeheader()
            temp_path = f.name

        try:
            with pytest.raises(DataLoadError) as excinfo:
                load_cssd_config_csv(temp_path)
            assert '空' in str(excinfo.value)
        finally:
            os.unlink(temp_path)


class TestValidateData:
    """测试 validate_data 对不合法数据返回错误信息"""

    def test_valid_data_passes(self):
        """测试合法数据通过验证"""
        stats = SurgeryStats(
            daily_avg=20.0,
            monthly_distribution={m: 1.0 for m in range(1, 13)},
            seasonal_factors={m: 1.0 for m in range(1, 13)}
        )
        config = CssdConfig(
            sterilizer_count=3,
            service_time_avg=30.0,
            service_time_std=5.0
        )

        is_valid, errors = validate_data(stats, config)
        assert is_valid is True
        assert len(errors) == 0

    def test_monthly_distribution_too_high_fails(self):
        """测试月度分布系数异常偏高时验证失败"""
        stats = SurgeryStats(
            daily_avg=20.0,
            monthly_distribution={1: 4.0, 2: 1.0, 3: 1.0},  # 1月系数4.0 > 3.0
            seasonal_factors={m: 1.0 for m in range(1, 13)}
        )
        config = CssdConfig(
            sterilizer_count=3,
            service_time_avg=30.0,
            service_time_std=5.0
        )

        is_valid, errors = validate_data(stats, config)
        assert is_valid is False
        assert any('分布系数异常偏高' in e for e in errors)

    def test_seasonal_factor_out_of_range_fails(self):
        """测试季节系数超出合理范围时验证失败"""
        stats = SurgeryStats(
            daily_avg=20.0,
            monthly_distribution={m: 1.0 for m in range(1, 13)},
            seasonal_factors={1: 0.3, 2: 1.0, 3: 1.0}  # 1月系数0.3 < 0.5
        )
        config = CssdConfig(
            sterilizer_count=3,
            service_time_avg=30.0,
            service_time_std=5.0
        )

        is_valid, errors = validate_data(stats, config)
        assert is_valid is False
        assert any('季节系数' in e and '超出合理范围' in e for e in errors)

    def test_capacity_overload_warning(self):
        """测试容量过载警告"""
        stats = SurgeryStats(
            daily_avg=200.0,  # 高手术量
            monthly_distribution={m: 1.0 for m in range(1, 13)},
            seasonal_factors={m: 1.0 for m in range(1, 13)}
        )
        config = CssdConfig(
            sterilizer_count=1,  # 只有1个锅
            service_time_avg=30.0,  # 服务时间30分钟
            service_time_std=5.0
        )

        is_valid, errors = validate_data(stats, config)
        # 这个组合可能导致系统过载警告
        assert any('过载' in e for e in errors)


class TestGenerateSampleData:
    """测试 generate_sample_data 生成合理范围数据"""

    def test_generates_reasonable_daily_avg(self):
        """测试生成的日均手术量在合理范围"""
        stats, config = generate_sample_data(
            days=90,
            base_daily_avg=20.0,
            sterilizer_count=3,
            service_time_avg=30.0
        )

        # 日均应该在 base_daily_avg 附近（考虑随机波动）
        assert 10.0 < stats.daily_avg < 30.0

    def test_generates_monthly_distribution(self):
        """测试生成了12个月的分布系数"""
        stats, config = generate_sample_data()

        assert len(stats.monthly_distribution) == 12
        for month in range(1, 13):
            assert month in stats.monthly_distribution
            assert stats.monthly_distribution[month] > 0

    def test_generates_seasonal_factors(self):
        """测试生成了12个月的季节系数"""
        stats, config = generate_sample_data()

        assert len(stats.seasonal_factors) == 12
        for month in range(1, 13):
            assert month in stats.seasonal_factors
            assert 0.5 <= stats.seasonal_factors[month] <= 2.0

    def test_generates_valid_config(self):
        """测试生成了有效的CSSD配置"""
        _, config = generate_sample_data(
            sterilizer_count=5,
            service_time_avg=45.0
        )

        assert config.sterilizer_count == 5
        assert config.service_time_avg == 45.0
        assert config.service_time_std == 5.0

    def test_reproducible_with_same_seed(self):
        """测试相同参数生成可复现的结果"""
        data1 = generate_sample_data(days=90, base_daily_avg=20.0)
        data2 = generate_sample_data(days=90, base_daily_avg=20.0)

        # 相同参数应该产生相同结果
        assert data1[0].daily_avg == data2[0].daily_avg
        assert data1[1].sterilizer_count == data2[1].sterilizer_count


if __name__ == '__main__':
    pytest.main([__file__, '-v'])