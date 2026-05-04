"""
test_report_generator.py - 单元测试：结果报告生成模块
"""

import pytest
import sys
import os

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'src'))

from models import BufferResult, CssdConfig, SimulationParams
from report_generator import (
    format_text_report,
    format_table_report,
    generate_summary,
    generate_risk_level,
    format_seasonal_warning,
    format_seasonal_table,
    _get_utilization_note,
    _get_risk_note,
)


@pytest.fixture
def buffer_result_safe():
    """风险安全状态的BufferResult fixture"""
    return BufferResult(
        avg_queue_length=3.0,
        prob_delay=0.05,
        recommended_buffer=10,
        utilization_rate=0.6,
        percentile_95_queue=8.0
    )


@pytest.fixture
def buffer_result_attention():
    """风险注意状态的BufferResult fixture"""
    return BufferResult(
        avg_queue_length=5.5,
        prob_delay=0.15,
        recommended_buffer=20,
        utilization_rate=0.75,
        percentile_95_queue=15.0
    )


@pytest.fixture
def buffer_result_danger():
    """风险危险状态的BufferResult fixture"""
    return BufferResult(
        avg_queue_length=12.0,
        prob_delay=0.30,
        recommended_buffer=40,
        utilization_rate=0.92,
        percentile_95_queue=30.0
    )


@pytest.fixture
def cssd_config():
    """标准CssdConfig fixture"""
    return CssdConfig(
        sterilizer_count=3,
        service_time_avg=30.0,
        service_time_std=5.0
    )


@pytest.fixture
def simulation_params():
    """标准SimulationParams fixture"""
    return SimulationParams(
        arrival_rate_lambda=10.0,
        service_rate_mu=2.0,
        num_servers_c=3,
        simulation_duration_days=30
    )


class TestFormatTextReport:
    """测试 format_text_report 生成非空报告"""

    def test_generates_non_empty_report(self, buffer_result_safe, cssd_config, simulation_params):
        """测试生成非空报告"""
        report = format_text_report(buffer_result_safe, cssd_config, simulation_params)
        assert report is not None
        assert len(report) > 0

    def test_report_contains_params(self, buffer_result_safe, cssd_config, simulation_params):
        """测试报告包含仿真参数"""
        report = format_text_report(buffer_result_safe, cssd_config, simulation_params)
        assert "仿真时长" in report
        assert "到达率" in report
        assert "服务率" in report
        assert "消毒锅数量" in report

    def test_report_contains_core_metrics(self, buffer_result_safe, cssd_config, simulation_params):
        """测试报告包含核心指标"""
        report = format_text_report(buffer_result_safe, cssd_config, simulation_params)
        assert "利用率" in report
        assert "平均排队长度" in report
        assert "95%分位排队长度" in report
        assert "延误概率" in report

    def test_report_contains_stock_recommendation(self, buffer_result_safe, cssd_config, simulation_params):
        """测试报告包含库存建议"""
        report = format_text_report(buffer_result_safe, cssd_config, simulation_params)
        assert "建议缓冲库存" in report
        assert "风险等级" in report

    def test_report_different_risk_levels(self, buffer_result_safe, buffer_result_attention, buffer_result_danger,
                                         cssd_config, simulation_params):
        """测试不同风险等级的报告内容差异"""
        report_safe = format_text_report(buffer_result_safe, cssd_config, simulation_params)
        report_danger = format_text_report(buffer_result_danger, cssd_config, simulation_params)

        # 安全状态应包含平稳相关描述
        assert "平稳" in report_safe or "充足" in report_safe
        # 危险状态应包含过载风险提示
        assert "过载" in report_danger or "风险" in report_danger


class TestGenerateSummary:
    """测试 generate_summary 包含关键数字"""

    def test_summary_contains_utilization(self, buffer_result_safe):
        """测试摘要包含利用率"""
        summary = generate_summary(buffer_result_safe)
        assert "利用率" in summary
        assert "60.0%" in summary or "60%" in summary

    def test_summary_contains_recommended_buffer(self, buffer_result_safe):
        """测试摘要包含建议库存"""
        summary = generate_summary(buffer_result_safe)
        assert "建议库存" in summary
        assert "10" in summary

    def test_summary_contains_prob_delay(self, buffer_result_safe):
        """测试摘要包含延误概率"""
        summary = generate_summary(buffer_result_safe)
        assert "延误概率" in summary

    def test_summary_contains_risk_level(self, buffer_result_safe):
        """测试摘要包含风险等级"""
        summary = generate_summary(buffer_result_safe)
        assert "安全" in summary

    def test_summary_safe_has_checkmark(self, buffer_result_safe):
        """测试安全摘要有勾号"""
        summary = generate_summary(buffer_result_safe)
        assert "✓" in summary

    def test_summary_attention_has_warning(self, buffer_result_attention):
        """测试注意摘要有警告符号"""
        summary = generate_summary(buffer_result_attention)
        assert "⚠" in summary

    def test_summary_danger_has_cross(self, buffer_result_danger):
        """测试危险摘要有叉号"""
        summary = generate_summary(buffer_result_danger)
        assert "✗" in summary


class TestGenerateRiskLevel:
    """测试 generate_risk_level 三档分类正确"""

    def test_risk_level_safe(self, buffer_result_safe):
        """测试风险等级-安全"""
        assert generate_risk_level(buffer_result_safe) == "安全"

    def test_risk_level_attention(self, buffer_result_attention):
        """测试风险等级-注意"""
        assert generate_risk_level(buffer_result_attention) == "注意"

    def test_risk_level_danger(self, buffer_result_danger):
        """测试风险等级-危险"""
        assert generate_risk_level(buffer_result_danger) == "危险"

    def test_risk_level_boundary_70_percent(self):
        """测试风险等级边界：利用率正好0.7时应为"注意"而非"安全" """
        # 0.7 正好在边界上，根据 models.py 的 risk_level 定义：<0.7为安全，>=0.7为注意
        result = BufferResult(avg_queue_length=5.0, prob_delay=0.10, recommended_buffer=15,
                             utilization_rate=0.70, percentile_95_queue=12.0)
        assert generate_risk_level(result) == "注意"

    def test_risk_level_boundary_85_percent(self):
        """测试风险等级边界：利用率正好0.85时应为"危险"而非"注意" """
        result = BufferResult(avg_queue_length=8.0, prob_delay=0.20, recommended_buffer=25,
                             utilization_rate=0.85, percentile_95_queue=20.0)
        assert generate_risk_level(result) == "危险"


class TestFormatTableReport:
    """测试 format_table_report 生成有效ASCII表格"""

    def test_generates_non_empty_table(self, buffer_result_safe):
        """测试生成非空表格"""
        table = format_table_report(buffer_result_safe)
        assert table is not None
        assert len(table) > 0

    def test_table_contains_headers(self, buffer_result_safe):
        """测试表格包含表头"""
        table = format_table_report(buffer_result_safe)
        assert "指标" in table
        assert "数值" in table
        assert "说明" in table

    def test_table_contains_all_metrics(self, buffer_result_safe):
        """测试表格包含所有指标"""
        table = format_table_report(buffer_result_safe)
        assert "利用率" in table
        assert "平均排队长度" in table
        assert "95%分位排队" in table
        assert "延误概率" in table
        assert "建议缓冲库存" in table
        assert "风险等级" in table

    def test_table_values_match_result(self, buffer_result_attention):
        """测试表格数值与结果一致"""
        table = format_table_report(buffer_result_attention)
        # 检查数值是否正确
        assert "75.00%" in table or "75.0%" in table
        assert "5.50" in table
        assert "20" in table
        assert "15.00" in table


class TestGetUtilizationNote:
    """测试 _get_utilization_note 辅助函数"""

    def test_note_sufficient_capacity(self):
        """测试产能充裕（<0.5）"""
        assert _get_utilization_note(0.4) == "产能充裕"

    def test_note_good_status(self):
        """测试运行良好（0.5-0.7）"""
        assert _get_utilization_note(0.6) == "运行良好"

    def test_note_needs_attention(self):
        """测试需要关注（0.7-0.85）"""
        assert _get_utilization_note(0.8) == "需要关注"

    def test_note_capacity_tight(self):
        """测试产能紧张（>=0.85）"""
        assert _get_utilization_note(0.9) == "产能紧张"


class TestGetRiskNote:
    """测试 _get_risk_note 辅助函数"""

    def test_note_stable_operation(self):
        """测试系统稳定可正常运营"""
        assert "稳定" in _get_risk_note(0.6) or "正常" in _get_risk_note(0.6)

    def test_note_optimize(self):
        """测试建议优化排班"""
        note = _get_risk_note(0.8)
        assert "优化" in note or "增加" in note

    def test_note_increase_sterilizers(self):
        """测试建议增加消毒锅"""
        assert "增加消毒锅" in _get_risk_note(0.9)


class TestFormatSeasonalWarning:
    """测试 format_seasonal_warning 季节性预警"""

    def test_warning_peak_season(self):
        """测试高峰期预警（季节系数>1.2）"""
        warning = format_seasonal_warning(1.3)
        assert "高峰期" in warning or "高峰" in warning
        assert "30%" in warning  # (1.3-1)*100 = 30

    def test_warning_slightly_high(self):
        """测试略高预警（1.0<季节系数<=1.2）"""
        warning = format_seasonal_warning(1.1)
        assert "季节" in warning
        assert "略高" in warning or "适当" in warning

    def test_warning_low_season(self):
        """测试低谷期提示（季节系数<0.8）"""
        warning = format_seasonal_warning(0.7)
        assert "低谷" in warning
        assert "减少" in warning or "节省" in warning

    def test_warning_normal_season(self):
        """测试正常季节"""
        warning = format_seasonal_warning(1.0)
        assert "正常" in warning


class TestFormatSeasonalTable:
    """测试 format_seasonal_table 季节系数表格"""

    def test_empty_factors_returns_message(self):
        """测试空季节系数返回提示信息"""
        result = format_seasonal_table({})
        assert "无" in result or "空" in result

    def test_table_contains_months(self):
        """测试表格包含12个月份"""
        factors = {1: 1.2, 6: 1.5, 12: 0.8}
        table = format_seasonal_table(factors)
        assert "一月" in table or "1月" in table
        assert "六月" in table or "6月" in table
        assert "十二月" in table or "12月" in table

    def test_table_contains_seasonal_factors(self):
        """测试表格包含季节系数"""
        factors = {3: 1.3, 9: 0.9}
        table = format_seasonal_table(factors)
        assert "1.30" in table or "1.3" in table
        assert "0.90" in table or "0.9" in table

    def test_table_contains_status(self):
        """测试表格包含状态标注"""
        factors = {1: 1.3, 6: 1.1, 12: 0.7}
        table = format_seasonal_table(factors)
        assert "高峰" in table or "偏高" in table
        assert "低谷" in table