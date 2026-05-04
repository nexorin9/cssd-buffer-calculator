"""
结果报告生成模块
生成结构化报告和CLI友好输出
"""

from typing import Optional, Dict
from tabulate import tabulate

from src.models import BufferResult, CssdConfig, SimulationParams
from src.confidence_interval import (
    ConfidenceIntervalResult,
    format_confidence_interval_report,
    run_replications,
    calculate_confidence_interval
)


def format_text_report(buffer_result: BufferResult, config: CssdConfig,
                       params: SimulationParams) -> str:
    """
    生成纯文本报告（CLI友好）

    Args:
        buffer_result: 缓冲库存计算结果
        config: CSSD配置
        params: 仿真参数

    Returns:
        格式化的文本报告
    """
    lines = []
    lines.append("=" * 60)
    lines.append("CSSD器械包缓冲库存分析报告")
    lines.append("=" * 60)
    lines.append("")

    # 基本参数
    lines.append("【仿真参数】")
    lines.append(f"  仿真时长: {params.simulation_duration_days} 天")
    lines.append(f"  到达率(λ): {params.arrival_rate_lambda:.4f} 手术/分钟")
    lines.append(f"  服务率(μ): {params.service_rate_mu:.4f} 器械包/分钟")
    lines.append(f"  消毒锅数量: {config.sterilizer_count} 台")
    lines.append(f"  平均服务时间: {config.service_time_avg:.1f} 分钟")
    lines.append("")

    # 核心指标
    lines.append("【核心指标】")
    lines.append(f"  利用率(ρ): {buffer_result.utilization_rate:.2%}")
    lines.append(f"  平均排队长度: {buffer_result.avg_queue_length:.2f} 个器械包")
    lines.append(f"  95%分位排队长度: {buffer_result.percentile_95_queue:.2f} 个器械包")
    lines.append(f"  延误概率(等待>10分钟): {buffer_result.prob_delay:.2%}")
    lines.append("")

    # 库存建议
    lines.append("【库存建议】")
    lines.append(f"  建议缓冲库存: {buffer_result.recommended_buffer} 个器械包")
    lines.append(f"  风险等级: {buffer_result.risk_level}")
    lines.append("")

    # 系统状态说明
    lines.append("【系统状态】")
    if buffer_result.utilization_rate < 0.7:
        lines.append("  系统运行平稳，消毒服务能力充足")
    elif buffer_result.utilization_rate < 0.85:
        lines.append("  系统处于警戒状态，建议关注高峰时段排队长度的变化")
    else:
        lines.append("  系统过载风险较高，建议增加消毒锅数量或优化服务流程")

    lines.append("")
    lines.append("=" * 60)

    return "\n".join(lines)


def format_table_report(buffer_result: BufferResult) -> str:
    """
    用tabulate生成ASCII表格

    Args:
        buffer_result: 缓冲库存计算结果

    Returns:
        格式化的表格报告
    """
    table_data = [
        ["指标", "数值", "说明"],
        ["利用率 (ρ)", f"{buffer_result.utilization_rate:.2%}",
         _get_utilization_note(buffer_result.utilization_rate)],
        ["平均排队长度", f"{buffer_result.avg_queue_length:.2f}", "个器械包"],
        ["95%分位排队", f"{buffer_result.percentile_95_queue:.2f}", "个器械包"],
        ["延误概率", f"{buffer_result.prob_delay:.2%}", "等待超过10分钟的比例"],
        ["建议缓冲库存", f"{buffer_result.recommended_buffer}", "个器械包"],
        ["风险等级", buffer_result.risk_level,
         _get_risk_note(buffer_result.utilization_rate)],
    ]

    return tabulate(table_data, headers="firstrow", tablefmt="grid")


def _get_utilization_note(utilization: float) -> str:
    """获取利用率说明"""
    if utilization < 0.5:
        return "产能充裕"
    elif utilization < 0.7:
        return "运行良好"
    elif utilization < 0.85:
        return "需要关注"
    else:
        return "产能紧张"


def _get_risk_note(utilization: float) -> str:
    """获取风险等级说明"""
    if utilization < 0.7:
        return "系统稳定，可正常运营"
    elif utilization < 0.85:
        return "建议优化排班或增加设备"
    else:
        return "建议立即增加消毒锅数量"


def generate_summary(buffer_result: BufferResult) -> str:
    """
    生成一句话摘要（供外层CLI直接打印）

    Args:
        buffer_result: 缓冲库存计算结果

    Returns:
        一句话摘要
    """
    risk_emoji = ""
    if buffer_result.risk_level == "安全":
        risk_emoji = "✓"
    elif buffer_result.risk_level == "注意":
        risk_emoji = "⚠"
    else:
        risk_emoji = "✗"

    summary = (
        f"{risk_emoji} 利用率{buffer_result.utilization_rate:.1%}，"
        f"建议库存{buffer_result.recommended_buffer}个，"
        f"延误概率{buffer_result.prob_delay:.1%}，"
        f"风险{buffer_result.risk_level}"
    )
    return summary


def generate_risk_level(buffer_result: BufferResult) -> str:
    """
    判断风险等级（安全/注意/危险）

    Args:
        buffer_result: 缓冲库存计算结果

    Returns:
        风险等级字符串
    """
    return buffer_result.risk_level


def format_seasonal_warning(seasonal_factor: float) -> str:
    """
    季节性预警信息

    Args:
        seasonal_factor: 季节系数（>1表示高峰期，<1表示低谷期）

    Returns:
        格式化的预警信息
    """
    if seasonal_factor > 1.2:
        return (
            f"【高峰期预警】季节系数={seasonal_factor:.2f}，"
            f"当前处于手术高峰期，建议增加{((seasonal_factor-1)*100):.0f}%的缓冲库存"
        )
    elif seasonal_factor > 1.0:
        return (
            f"【季节提示】季节系数={seasonal_factor:.2f}，"
            f"略高于平均水平，建议适当增加库存"
        )
    elif seasonal_factor < 0.8:
        return (
            f"【低谷期提示】季节系数={seasonal_factor:.2f}，"
            f"当前处于手术低谷期，可适当减少库存以节省成本"
        )
    else:
        return (
            f"【正常季节】季节系数={seasonal_factor:.2f}，"
            f"库存建议维持常规水平"
        )


def format_seasonal_table(seasonal_factors: dict) -> str:
    """
    生成季节系数表格

    Args:
        seasonal_factors: 月份到季节系数的字典 {month: factor}

    Returns:
        格式化的季节系数表格
    """
    if not seasonal_factors:
        return "无季节系数数据"

    month_names = {
        1: "一月", 2: "二月", 3: "三月", 4: "四月",
        5: "五月", 6: "六月", 7: "七月", 8: "八月",
        9: "九月", 10: "十月", 11: "十一月", 12: "十二月"
    }

    table_data = [["月份", "季节系数", "状态"]]
    for month in range(1, 13):
        factor = seasonal_factors.get(month, 1.0)
        if factor > 1.2:
            status = "高峰期"
        elif factor > 1.0:
            status = "偏高"
        elif factor < 0.8:
            status = "低谷期"
        else:
            status = "正常"
        table_data.append([
            month_names.get(month, str(month)),
            f"{factor:.2f}",
            status
        ])

    return tabulate(table_data, headers="firstrow", tablefmt="grid")


def add_confidence_interval_to_report(
    text_report: str,
    ci_results: Dict[str, ConfidenceIntervalResult],
    include_recommended: bool = True
) -> str:
    """
    将置信区间信息添加到文本报告末尾

    Args:
        text_report: 原始文本报告
        ci_results: 置信区间结果字典
        include_recommended: 是否包含建议库存

    Returns:
        添加置信区间后的完整报告
    """
    lines = text_report.split("\n")

    # 找到合适的插入位置（在"系统状态"之后）
    ci_section = format_confidence_interval_report(ci_results, include_recommended)
    ci_lines = ci_section.split("\n")

    # 在倒数第二行（"=" 之前）插入置信区间部分
    insert_idx = len(lines) - 1
    lines.insert(insert_idx, "")
    for i, ci_line in enumerate(ci_lines):
        lines.insert(insert_idx + 1 + i, ci_line)

    return "\n".join(lines)


def generate_ci_table_report(
    ci_results: Dict[str, ConfidenceIntervalResult]
) -> str:
    """
    生成包含置信区间的表格报告

    Args:
        ci_results: 置信区间结果字典

    Returns:
        格式化的表格报告
    """
    table_data = [
        ["指标", "均值", "95%置信区间", "标准误"]
    ]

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
            mean_str = f"{ci.mean:.2%}"
            ci_str = f"[{ci.lower:.2%} - {ci.upper:.2%}]"
        elif metric == "utilization_rate":
            mean_str = f"{ci.mean:.2%}"
            ci_str = f"[{ci.lower:.2%} - {ci.upper:.2%}]"
        elif metric == "recommended_buffer":
            mean_str = f"{ci.mean:.1f}"
            ci_str = f"[{ci.lower:.1f} - {ci.upper:.1f}]"
        else:
            mean_str = f"{ci.mean:.2f}"
            ci_str = f"[{ci.lower:.2f} - {ci.upper:.2f}]"

        table_data.append([
            name,
            mean_str,
            ci_str,
            f"{ci.std_error:.4f}"
        ])

    return tabulate(table_data, headers="firstrow", tablefmt="grid")
