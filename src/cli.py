"""
CSSD器械包缓冲库存计算器 - CLI主入口
使用Click库实现命令行界面
"""

import click
import sys
import os
from typing import Optional, Dict, Any

from src.models import SimulationParams, CssdConfig, BufferResult, ValidationError
from src.data_loader import (
    load_surgery_stats_csv,
    load_cssd_config_csv,
    generate_sample_data,
    validate_data,
    calculate_monthly_distribution,
    calculate_seasonal_factors,
    DataLoadError
)
from src.simulator import run_simulation, set_random_seed
from src.buffer_calculator import (
    create_buffer_result_from_simulation,
    calculate_utilization_rate,
    generate_stock_recommendation_with_current,
    calculate_emergency_threshold
)
from src.report_generator import (
    format_text_report,
    format_table_report,
    generate_summary,
    generate_risk_level,
    format_seasonal_warning,
    format_seasonal_table
)
from src.visualizer import (
    plot_queue_timeline,
    plot_utilization_bar,
    plot_buffer_comparison,
    plot_seasonal_factors
)
from src.scenario_comparator import (
    compare_scenarios,
    find_optimal_servers,
    find_break_even_point,
    format_scenario_comparison_table,
    format_optimal_servers_table
)
from src.exporter import (
    export_result_json,
    export_result_csv,
    export_full_report_text,
    ExportError
)
from src.config_manager import load_config


# 全局状态：存储已导入的数据
_loaded_surgery_stats = None
_loaded_cssd_config = None
_loaded_daily_data = None


class CSSDError(click.ClickException):
    """CSSD工具自定义异常基类"""

    def __init__(self, message: str, hint: str = None):
        super().__init__(message)
        self.hint = hint

    def format_message(self):
        """格式化错误消息，包含提示信息"""
        msg = super().format_message()
        if self.hint:
            msg += f"\n💡 提示: {self.hint}"
        return msg


class ParameterValidationError(CSSDError):
    """参数验证错误"""

    def __init__(self, param_name: str, reason: str, valid_range: str = None):
        hint = f"请检查参数 '{param_name}' 的值"
        if valid_range:
            hint += f"，有效范围: {valid_range}"
        super().__init__(
            f"参数 '{param_name}' 验证失败: {reason}",
            hint=hint
        )


class DataFileError(CSSDError):
    """数据文件错误"""

    def __init__(self, filepath: str, reason: str, suggestion: str = None):
        hint = suggestion or f"请确保文件存在且格式正确。示例: data/sample_surgery_daily.csv"
        super().__init__(
            f"数据文件错误: {reason}",
            hint=hint
        )


class SystemUnstableError(CSSDError):
    """系统不稳定错误"""

    def __init__(self, utilization_rate: float, arrival_rate: float, service_rate: float, servers: int):
        hint = (
            "解决方案: 1) 增加消毒锅数量 (--servers)；"
            "2) 降低手术到达率；3) 缩短平均服务时间"
        )
        super().__init__(
            f"系统不稳定！当前利用率 ρ = λ/(c×μ) = {utilization_rate:.2%} >= 100%",
            hint=hint
        )
        self.utilization_rate = utilization_rate
        self.arrival_rate = arrival_rate
        self.service_rate = service_rate
        self.servers = servers


# 可用的预设配置列表
AVAILABLE_PRESETS = {
    'tier3': '三甲医院（大型综合医院，日均80-120台手术）',
    'community': '社区医院（基层医疗机构，日均5-15台手术）',
    'specialized': '专科医院（骨科/心外等，季节波动大）',
}

# 预设名称到文件名的映射
PRESET_FILENAME_MAP = {
    'tier3': 'tier3_hospital.yaml',
    'community': 'community_hospital.yaml',
    'specialized': 'specialized_surgery.yaml',
}


def _load_preset(preset_name: str) -> Dict[str, Any]:
    """加载预设配置

    Args:
        preset_name: 预设名称（tier3, community, specialized）

    Returns:
        预设配置字典

    Raises:
        click.ClickException: 预设不存在时抛出
    """
    # 尝试从 data/presets/ 目录加载
    base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    filename = PRESET_FILENAME_MAP.get(preset_name, f'{preset_name}.yaml')
    preset_path = os.path.join(base_dir, 'data', 'presets', filename)

    if os.path.exists(preset_path):
        try:
            config = load_config(preset_path)
            return config
        except Exception as e:
            raise click.ClickException(f"加载预设 '{preset_name}' 失败: {e}")

    raise click.ClickException(
        f"未找到预设 '{preset_name}'。"
        f"可用预设: {', '.join(AVAILABLE_PRESETS.keys())}"
    )


def _get_surgery_stats():
    """获取已导入的手术统计数据，若无则生成示例数据"""
    global _loaded_surgery_stats, _loaded_daily_data
    if _loaded_surgery_stats is None:
        # 生成默认示例数据
        surgery_stats, cssd_config = generate_sample_data(
            days=90,
            base_daily_avg=20.0,
            sterilizer_count=3,
            service_time_avg=30.0
        )
        _loaded_surgery_stats = surgery_stats
        _loaded_daily_data = [surgery_stats.daily_avg] * 90
    return _loaded_surgery_stats, _loaded_daily_data


def _get_cssd_config():
    """获取已导入的CSSD配置，若无则生成默认配置"""
    global _loaded_cssd_config
    if _loaded_cssd_config is None:
        _, cssd_config = generate_sample_data(
            days=90,
            base_daily_avg=20.0,
            sterilizer_count=3,
            service_time_avg=30.0
        )
        _loaded_cssd_config = cssd_config
    return _loaded_cssd_config


@click.group()
@click.option(
    '--verbose', '-v',
    is_flag=True,
    help='输出详细日志，包括仿真过程、中间计算结果和警告信息'
)
@click.option(
    '--output-file', '-o',
    type=click.Path(dir_okay=False, writable=True),
    help='将输出重定向到指定文件（而非打印到终端）'
)
@click.pass_context
def cssd_buffer(ctx, verbose, output_file):
    """CSSD器械包缓冲库存计算器

    用排队论M/M/c模型模拟手术到达率与消毒服务率，
    帮助消毒供应室计算安全缓冲库存。
    """
    ctx.ensure_object(dict)
    ctx.obj['verbose'] = verbose
    ctx.obj['output_file'] = output_file


@cssd_buffer.command()
@click.option(
    '--days', '-d',
    default=30,
    type=int,
    help='仿真天数，默认为30天。较长的仿真时间可以获得更稳定的统计结果，建议至少14天'
)
@click.option(
    '--arrival-rate', '-a',
    type=float,
    help='到达率 λ（每分钟到达的手术器械包数）。如果未指定，将根据已导入的日均手术量自动计算'
)
@click.option(
    '--service-rate', '-s',
    type=float,
    help='服务率 μ（每分钟服务完成的器械包数）。如果未指定，将根据CSSD配置中的平均服务时间自动计算。计算公式: μ = 1/平均服务时间'
)
@click.option(
    '--servers', '-c',
    type=int,
    help='消毒锅数量（服务台数量 c）。必须 >= 1。如果未指定，将使用已导入的CSSD配置或默认值3'
)
@click.option(
    '--seed',
    type=int,
    default=42,
    help='随机种子（用于仿真结果复现）。相同种子保证相同随机序列，默认为42'
)
@click.option(
    '--preset', '-p',
    type=click.Choice(['tier3', 'community', 'specialized']),
    help='使用预置配置模板快速设置参数。可选: tier3（三甲医院）、community（社区医院）、specialized（专科医院）'
)
@click.pass_context
def simulate(ctx, days, arrival_rate, service_rate, servers, seed, preset):
    """运行M/M/c排队仿真

    示例：
        cssd-buffer simulate --days 30 --arrival-rate 0.3 --service-rate 0.05 --servers 3
    """
    verbose = ctx.obj.get('verbose', False)

    # 设置随机种子
    set_random_seed(seed)

    # 如果指定了预设配置，加载预设
    if preset:
        preset_config = _load_preset(preset)
        if verbose:
            click.echo(f"已加载预设配置: {AVAILABLE_PRESETS.get(preset, preset)}")
            if 'description' in preset_config:
                click.echo(f"  {preset_config['description']}")

        # 从预设中提取参数（仅在命令行未指定时使用）
        if arrival_rate is None and 'arrival_rate_lambda' in preset_config.get('simulation', {}):
            arrival_rate = preset_config['simulation']['arrival_rate_lambda']
        if service_rate is None and 'service_rate_mu' in preset_config.get('simulation', {}):
            service_rate = preset_config['simulation']['service_rate_mu']
        if servers is None and 'sterilizer_count' in preset_config.get('cssd', {}):
            servers = preset_config['cssd']['sterilizer_count']
        if 'simulation_duration_days' in preset_config.get('simulation', {}):
            # 只有在命令行未指定非默认值时才使用预设的 days
            pass  # days 始终使用命令行值

    # 获取或使用提供的参数
    surgery_stats, _ = _get_surgery_stats()
    cssd_config = _get_cssd_config()

    # 如果指定了预设配置，更新 cssd_config 以反映预设的 sterilizer_count
    if preset and preset_config:
        cssd_config = CssdConfig(
            sterilizer_count=preset_config['cssd']['sterilizer_count'],
            service_time_avg=preset_config['cssd']['service_time_avg'],
            service_time_std=preset_config['cssd'].get('service_time_std', 5.0)
        )

    # 如果命令行提供了参数，覆盖默认配置
    if arrival_rate is None:
        # 从日均手术量计算到达率（假设均匀分布）
        daily_avg = surgery_stats.daily_avg
        arrival_rate = daily_avg / (24 * 60)  # 转换为每分钟到达数
        click.echo(f"使用日均手术量 {daily_avg:.1f}，计算到达率 λ = {arrival_rate:.6f}")

    if service_rate is None:
        service_rate = 1.0 / cssd_config.service_time_avg  # 从服务时间计算服务率

    if servers is None:
        servers = cssd_config.sterilizer_count

    # 验证参数
    if arrival_rate <= 0:
        raise ParameterValidationError(
            "arrival-rate", "必须大于0", "λ > 0"
        )
    if service_rate <= 0:
        raise ParameterValidationError(
            "service-rate", "必须大于0", "μ > 0"
        )
    if servers < 1:
        raise ParameterValidationError(
            "servers", "必须大于等于1", "c >= 1"
        )

    # 验证系统稳定性：ρ = λ/(c*μ) 必须 < 1
    utilization_rate = arrival_rate / (servers * service_rate)
    if utilization_rate >= 1.0:
        raise SystemUnstableError(utilization_rate, arrival_rate, service_rate, servers)
    if utilization_rate >= 0.85:
        click.echo(f"⚠ 警告: 利用率较高 ({utilization_rate:.1%})，系统接近满负荷运行")

    if verbose:
        click.echo(f"仿真参数: 天数={days}, λ={arrival_rate:.6f}, μ={service_rate:.6f}, c={servers}")

    # 创建仿真参数
    try:
        params = SimulationParams(
            arrival_rate_lambda=arrival_rate,
            service_rate_mu=service_rate,
            num_servers_c=servers,
            simulation_duration_days=days
        )
    except ValidationError as e:
        raise click.ClickException(f"参数验证失败: {e}")

    # 运行仿真
    click.echo(f"正在运行仿真（随机种子={seed}）...")
    simulation_result = run_simulation(params, verbose=verbose)

    # 计算缓冲库存结果
    buffer_result = create_buffer_result_from_simulation(
        simulation_result,
        arrival_rate,
        service_rate,
        servers
    )

    # 输出结果
    click.echo("\n" + format_text_report(buffer_result, cssd_config, params))
    click.echo("\n" + generate_summary(buffer_result))


@cssd_buffer.command()
@click.option(
    '--surgery-file', '-sf',
    type=click.Path(exists=True),
    help='历史手术量CSV文件路径。CSV需包含 date 和 count/surgery_count 列，支持中文列名如"日期"、"手术量"'
)
@click.option(
    '--cssd-file', '-cf',
    type=click.Path(exists=True),
    help='CSSD配置CSV文件路径。CSV需包含 sterilizer_count/service_time_avg 列，支持中文列名如"消毒锅数量"、"平均服务时间"'
)
@click.pass_context
def import_data(ctx, surgery_file, cssd_file):
    """导入历史数据

    示例：
        cssd-buffer import-data --surgery-file data/sample_surgery_daily.csv --cssd-file data/sample_cssd_config.csv
    """
    global _loaded_surgery_stats, _loaded_cssd_config, _loaded_daily_data

    verbose = ctx.obj.get('verbose', False)

    if surgery_file is None and cssd_file is None:
        raise click.ClickException("请至少提供 --surgery-file 或 --cssd-file")

    # 导入手术数据
    if surgery_file:
        try:
            if verbose:
                click.echo(f"正在导入手术数据: {surgery_file}")

            daily_counts, monthly_totals = load_surgery_stats_csv(surgery_file)

            # 计算统计数据
            daily_avg = sum(daily_counts) / len(daily_counts) if daily_counts else 0
            monthly_distribution = calculate_monthly_distribution(daily_counts, monthly_totals)
            seasonal_factors = calculate_seasonal_factors(daily_counts, monthly_totals)

            from src.models import SurgeryStats
            _loaded_surgery_stats = SurgeryStats(
                daily_avg=daily_avg,
                monthly_distribution=monthly_distribution,
                seasonal_factors=seasonal_factors
            )
            _loaded_daily_data = daily_counts

            click.echo(f"✓ 成功导入手术数据: {len(daily_counts)} 天记录")
            click.echo(f"  日均手术量: {daily_avg:.2f}")

        except DataLoadError as e:
            raise click.ClickException(f"导入手术数据失败: {e}")

    # 导入CSSD配置
    if cssd_file:
        try:
            if verbose:
                click.echo(f"正在导入CSSD配置: {cssd_file}")

            config_dict = load_cssd_config_csv(cssd_file)
            _loaded_cssd_config = CssdConfig(
                sterilizer_count=config_dict['sterilizer_count'],
                service_time_avg=config_dict['service_time_avg'],
                service_time_std=config_dict.get('service_time_std', 5.0)
            )

            click.echo(f"✓ 成功导入CSSD配置")
            click.echo(f"  消毒锅数量: {_loaded_cssd_config.sterilizer_count}")
            click.echo(f"  平均服务时间: {_loaded_cssd_config.service_time_avg:.1f} 分钟")

        except DataLoadError as e:
            raise click.ClickException(f"导入CSSD配置失败: {e}")

    # 数据验证
    if _loaded_surgery_stats and _loaded_cssd_config:
        is_valid, errors = validate_data(_loaded_surgery_stats, _loaded_cssd_config)
        if is_valid:
            click.echo("✓ 数据验证通过")
        else:
            click.echo("⚠ 数据验证警告:")
            for error in errors:
                click.echo(f"  - {error}")


@cssd_buffer.command()
@click.option(
    '--current-stock', '-cs',
    type=int,
    help='当前库存数量（器械包个数）。用于与建议库存对比，计算是否充足及缺口数量'
)
@click.option(
    '--month', '-m',
    type=int,
    help='目标月份（1-12），用于季节系数调整。不同月份手术量不同，高峰季节需要更高的缓冲库存。默认为4月（春秋高峰期）'
)
@click.pass_context
def recommend(ctx, current_stock, month):
    """基于已导入数据生成库存建议

    示例：
        cssd-buffer recommend --current-stock 50 --month 3
    """
    global _loaded_surgery_stats, _loaded_cssd_config

    verbose = ctx.obj.get('verbose', False)

    # 确保有数据
    if _loaded_surgery_stats is None or _loaded_cssd_config is None:
        click.echo("⚠ 警告: 未导入数据，使用示例数据进行演示")

    surgery_stats, daily_data = _get_surgery_stats()
    cssd_config = _get_cssd_config()

    # 计算到达率和服务率
    arrival_rate = surgery_stats.daily_avg / (24 * 60)
    service_rate = 1.0 / cssd_config.service_time_avg

    if verbose:
        click.echo(f"到达率 λ = {arrival_rate:.6f}")
        click.echo(f"服务率 μ = {service_rate:.6f}")

    # 运行仿真
    params = SimulationParams(
        arrival_rate_lambda=arrival_rate,
        service_rate_mu=service_rate,
        num_servers_c=cssd_config.sterilizer_count,
        simulation_duration_days=30
    )

    click.echo("正在运行仿真...")
    simulation_result = run_simulation(params, verbose=False)
    buffer_result = create_buffer_result_from_simulation(
        simulation_result,
        arrival_rate,
        service_rate,
        cssd_config.sterilizer_count
    )

    # 获取季节系数
    target_month = month if month else 4  # 默认4月（春秋高峰期）
    seasonal_factor = surgery_stats.get_seasonal_factor(target_month)

    # 生成库存建议
    if current_stock is not None:
        recommendation = generate_stock_recommendation_with_current(
            current_stock,
            buffer_result.recommended_buffer,
            seasonal_factor
        )
        click.echo(f"\n【库存建议】")
        click.echo(f"  当前库存: {recommendation.current_stock} 个")
        click.echo(f"  建议缓冲库存: {recommendation.recommended_buffer} 个")
        click.echo(f"  季节调整后建议: {recommendation.adjusted_recommendation} 个")
        click.echo(f"  季节系数: {seasonal_factor:.2f}")
        if recommendation.is_sufficient:
            click.echo(f"  状态: ✓ 库存充足")
        else:
            click.echo(f"  状态: ⚠ 库存不足，缺口 {recommendation.shortage} 个")
    else:
        click.echo(f"\n【库存建议】")
        click.echo(f"  建议缓冲库存: {buffer_result.recommended_buffer} 个")
        click.echo(f"  季节系数调整({target_month}月): {seasonal_factor:.2f}")
        click.echo(f"  季节调整后: {int(buffer_result.recommended_buffer * seasonal_factor)} 个")

    # 输出风险等级
    click.echo(f"\n【风险评估】")
    click.echo(f"  利用率: {buffer_result.utilization_rate:.2%}")
    click.echo(f"  风险等级: {buffer_result.risk_level}")

    # 输出季节预警
    if seasonal_factor != 1.0:
        click.echo(f"\n{format_seasonal_warning(seasonal_factor)}")

    # 输出应急阈值
    threshold = calculate_emergency_threshold(buffer_result)
    click.echo(f"\n【应急阈值】")
    click.echo(f"  低预警线: {threshold.low_threshold} 个")
    click.echo(f"  中预警线: {threshold.medium_threshold} 个")
    click.echo(f"  高预警线: {threshold.high_threshold} 个")


@cssd_buffer.command()
@click.option(
    '--format', '-f',
    type=click.Choice(['text', 'table']),
    default='text',
    help='报告输出格式: text（纯文本，适合保存和脚本处理）或 table（ASCII表格，适合终端查看）'
)
@click.option(
    '--visual', '-V',
    is_flag=True,
    help='启用可视化输出（ASCII图形）。显示利用率进度条、队列时间线、库存对比图和季节系数雷达图'
)
@click.option(
    '--export-json', '-ej',
    type=click.Path(dir_okay=False, writable=True),
    help='将仿真结果导出为JSON文件到指定路径。包含利用率、延误概率、建议库存等完整数据'
)
@click.option(
    '--export-csv', '-ec',
    type=click.Path(dir_okay=False, writable=True),
    help='将仿真结果导出为CSV文件到指定路径。适合在Excel或其他数据分析工具中进一步处理'
)
@click.pass_context
def report(ctx, format, visual, export_json, export_csv):
    """生成完整分析报告

    示例：
        cssd-buffer report --format table
        cssd-buffer report --format text --visual
    """
    global _loaded_surgery_stats, _loaded_cssd_config

    surgery_stats, daily_data = _get_surgery_stats()
    cssd_config = _get_cssd_config()

    # 运行仿真获取结果
    arrival_rate = surgery_stats.daily_avg / (24 * 60)
    service_rate = 1.0 / cssd_config.service_time_avg

    params = SimulationParams(
        arrival_rate_lambda=arrival_rate,
        service_rate_mu=service_rate,
        num_servers_c=cssd_config.sterilizer_count,
        simulation_duration_days=30
    )

    click.echo("正在生成报告...")
    simulation_result = run_simulation(params, verbose=False)
    buffer_result = create_buffer_result_from_simulation(
        simulation_result,
        arrival_rate,
        service_rate,
        cssd_config.sterilizer_count
    )

    # 导出结果
    if export_json:
        try:
            export_result_json(buffer_result, export_json)
            click.echo(f"✓ 已导出JSON结果到: {export_json}")
        except ExportError as e:
            raise click.ClickException(f"导出JSON失败: {e}")

    if export_csv:
        try:
            export_result_csv(buffer_result, export_csv)
            click.echo(f"✓ 已导出CSV结果到: {export_csv}")
        except ExportError as e:
            raise click.ClickException(f"导出CSV失败: {e}")

    # 输出报告
    if format == 'table':
        click.echo("\n" + format_table_report(buffer_result))
    else:
        click.echo(format_text_report(buffer_result, cssd_config, params))

    # 季节系数表
    if surgery_stats.seasonal_factors:
        click.echo("\n【季节系数】")
        click.echo(format_seasonal_table(surgery_stats.seasonal_factors))

    # 风险等级摘要
    click.echo(f"\n{generate_summary(buffer_result)}")

    # 可视化输出
    if visual:
        click.echo("\n【可视化】")
        seasonal_factors = surgery_stats.seasonal_factors if surgery_stats else {}
        _show_visualization(buffer_result, cssd_config, simulation_result.get("events", []), seasonal_factors)


def _show_visualization(buffer_result, cssd_config, events, seasonal_factors):
    """显示ASCII可视化图表"""
    # 利用率条形图
    click.echo(plot_utilization_bar(buffer_result.utilization_rate))

    # 队列时间线图（如果有事件数据）
    if events:
        click.echo("\n" + plot_queue_timeline(events))

    # 建议库存对比图（使用recommended作为当前值的参考）
    recommended = buffer_result.recommended_buffer
    click.echo("\n" + plot_buffer_comparison(recommended, recommended))

    # 季节系数雷达图（如果有季节数据）
    if seasonal_factors:
        click.echo("\n" + plot_seasonal_factors(seasonal_factors))


@cssd_buffer.command()
@click.pass_context
def interactive(ctx):
    """交互式参数输入模式

    示例：
        cssd-buffer interactive
    """
    click.echo("=" * 50)
    click.echo("CSSD缓冲库存计算器 - 交互模式")
    click.echo("=" * 50)

    # 输入仿真天数
    days = click.prompt('仿真天数', default=30, type=int)
    if days <= 0:
        raise click.ClickException("仿真天数必须 > 0")

    # 输入日均手术量
    daily_avg = click.prompt('日均手术量', default=20.0, type=float)
    if daily_avg <= 0:
        raise click.ClickException("日均手术量必须 > 0")

    # 输入消毒锅数量
    sterilizer_count = click.prompt('消毒锅数量', default=3, type=int)
    if sterilizer_count < 1:
        raise click.ClickException("消毒锅数量必须 >= 1")

    # 输入平均服务时间
    service_time = click.prompt('平均服务时间（分钟）', default=30.0, type=float)
    if service_time <= 0:
        raise click.ClickException("服务时间必须 > 0")

    # 输入当前库存
    current_stock = click.prompt('当前库存数量', default=50, type=int)
    if current_stock < 0:
        raise click.ClickException("库存数量不能为负")

    # 输入目标月份
    month = click.prompt('目标月份（1-12）', default=4, type=int)
    if month < 1 or month > 12:
        raise click.ClickException("月份必须在1-12之间")

    # 计算参数
    arrival_rate = daily_avg / (24 * 60)
    service_rate = 1.0 / service_time

    # 创建配置
    cssd_config = CssdConfig(
        sterilizer_count=sterilizer_count,
        service_time_avg=service_time
    )

    # 创建仿真参数
    params = SimulationParams(
        arrival_rate_lambda=arrival_rate,
        service_rate_mu=service_rate,
        num_servers_c=sterilizer_count,
        simulation_duration_days=days
    )

    # 运行仿真
    click.echo("\n正在运行仿真，请稍候...")
    simulation_result = run_simulation(params, verbose=False)
    buffer_result = create_buffer_result_from_simulation(
        simulation_result,
        arrival_rate,
        service_rate,
        sterilizer_count
    )

    # 生成建议
    recommendation = generate_stock_recommendation_with_current(
        current_stock,
        buffer_result.recommended_buffer,
        1.0  # 使用默认季节系数
    )

    # 输出结果
    click.echo("\n" + "=" * 50)
    click.echo("计算结果")
    click.echo("=" * 50)
    click.echo(f"利用率: {buffer_result.utilization_rate:.2%}")
    click.echo(f"建议缓冲库存: {buffer_result.recommended_buffer} 个")
    click.echo(f"当前库存: {current_stock} 个")

    if recommendation.is_sufficient:
        click.echo(f"状态: ✓ 库存充足")
    else:
        click.echo(f"状态: ⚠ 库存不足，缺口 {recommendation.shortage} 个")

    click.echo(f"风险等级: {buffer_result.risk_level}")
    click.echo(f"延误概率: {buffer_result.prob_delay:.2%}")


@cssd_buffer.command()
@click.option(
    '--scenarios-file', '-sf',
    type=click.Path(exists=True),
    help='场景配置文件路径（CSV格式）。CSV需包含 arrival_rate, service_rate, num_servers, [days] 列。可用 --scenarios-file data/sample_scenarios.csv 测试'
)
@click.option(
    '--arrival-rates', '-a',
    multiple=True,
    type=float,
    help='到达率λ列表（多个值用空格分隔）。例如: --arrival-rates 0.2 0.3 0.4'
)
@click.option(
    '--service-rate', '-s',
    type=float,
    help='服务率μ（单个值）。例如: --service-rate 0.05 表示每分钟服务0.05个器械包'
)
@click.option(
    '--servers', '-c',
    multiple=True,
    type=int,
    help='锅数列表（多个值用空格分隔）。例如: --servers 2 3 4 5 会对比不同锅数配置'
)
@click.option(
    '--days', '-d',
    default=30,
    type=int,
    help='仿真天数（默认30天）。每个场景都会运行指定天数的仿真'
)
@click.option(
    '--find-optimal',
    is_flag=True,
    help='自动寻找最优锅数配置。分析到达率和服务率，返回利用率在70%-85%之间的推荐锅数'
)
@click.option(
    '--find-breakeven',
    is_flag=True,
    help='寻找盈亏平衡点。分析不同到达率下系统达到100%利用率时的临界到达率'
)
@click.pass_context
def scenario(ctx, scenarios_file, arrival_rates, service_rate, servers, days, find_optimal, find_breakeven):
    """多场景对比分析

    示例：
        cssd-buffer scenario --scenarios-file data/sample_scenarios.csv
        cssd-buffer scenario --arrival-rates 0.2 0.3 0.4 --service-rate 0.05 --servers 2 3 4
        cssd-buffer scenario --find-optimal --arrival-rate 0.3 --service-rate 0.05
        cssd-buffer scenario --find-breakeven --arrival-rates 0.1 0.2 0.3 --service-rate 0.05 --servers 3
    """
    verbose = ctx.obj.get('verbose', False)

    # 寻找最优锅数模式
    if find_optimal:
        if not arrival_rates or len(arrival_rates) != 1:
            raise click.ClickException("寻找最优锅数需要提供单个 --arrival-rate")
        if service_rate is None:
            raise click.ClickException("寻找最优锅数需要提供 --service-rate")

        lambda_val = arrival_rates[0]
        mu_val = service_rate

        click.echo(f"正在分析最优锅数配置...")
        click.echo(f"到达率 λ = {lambda_val:.4f}, 服务率 μ = {mu_val:.4f}")

        result = find_optimal_servers(lambda_val, mu_val, max_servers=10, seed=42)

        click.echo(f"\n【最优锅数分析结果】")
        click.echo(f"  推荐锅数: {result.optimal_servers}")
        click.echo(f"  对应利用率: {result.utilization_rate:.1%}")
        click.echo(f"  平均队列长度: {result.avg_queue_length:.2f}")
        click.echo(f"  建议缓冲库存: {result.recommended_buffer}")

        click.echo(f"\n【各方案对比】")
        click.echo(format_optimal_servers_table(result.all_results))
        return

    # 寻找盈亏平衡点模式
    if find_breakeven:
        if not arrival_rates:
            raise click.ClickException("寻找盈亏平衡点需要提供 --arrival-rates")
        if service_rate is None:
            raise click.ClickException("寻找盈亏平衡点需要提供 --service-rate")
        if not servers or len(servers) != 1:
            raise click.ClickException("寻找盈亏平衡点需要提供单个 --servers")

        mu_val = service_rate
        c = servers[0]
        lambda_list = list(arrival_rates)

        click.echo(f"正在分析盈亏平衡点...")
        click.echo(f"服务率 μ = {mu_val:.4f}, 锅数 c = {c}")

        result = find_break_even_point(lambda_list, mu_val, c)

        click.echo(f"\n【盈亏平衡分析结果】")
        click.echo(f"  临界到达率 (ρ=100%): {result.break_even_lambda:.4f}")
        click.echo(f"  当前利用率: {result.utilization_at_lambda:.1%}")
        click.echo(f"  系统状态: {'过载' if result.is_overloaded else '正常'}")
        return

    # 场景文件模式
    if scenarios_file:
        import csv
        scenarios = []

        try:
            with open(scenarios_file, 'r', encoding='utf-8') as f:
                reader = csv.DictReader(f)
                for row in reader:
                    params = SimulationParams(
                        arrival_rate_lambda=float(row['arrival_rate']),
                        service_rate_mu=float(row['service_rate']),
                        num_servers_c=int(row['num_servers']),
                        simulation_duration_days=int(row.get('days', days))
                    )
                    scenarios.append(params)

            if not scenarios:
                raise click.ClickException("场景文件中没有有效的场景配置")

            click.echo(f"正在对比 {len(scenarios)} 个场景...")

            results = compare_scenarios(scenarios, verbose=verbose)

            click.echo(f"\n【场景对比结果】")
            click.echo(format_scenario_comparison_table(results))
            return

        except KeyError as e:
            raise click.ClickException(f"场景文件格式错误，缺少必要列: {e}")
        except ValueError as e:
            raise click.ClickException(f"场景文件数据格式错误: {e}")

    # 参数组合模式
    if not arrival_rates or service_rate is None or not servers:
        raise click.ClickException("请提供场景文件或使用 --arrival-rates + --service-rate + --servers 指定参数")

    # 生成所有参数组合
    scenarios = []
    for lam in arrival_rates:
        for c in servers:
            params = SimulationParams(
                arrival_rate_lambda=lam,
                service_rate_mu=service_rate,
                num_servers_c=c,
                simulation_duration_days=days
            )
            scenarios.append(params)

    click.echo(f"正在对比 {len(scenarios)} 个场景组合...")
    results = compare_scenarios(scenarios, verbose=verbose)

    click.echo(f"\n【场景对比结果】")
    click.echo(format_scenario_comparison_table(results))


def main():
    """主入口函数"""
    try:
        cssd_buffer(obj={})
    except CSSDError as e:
        click.echo(f"❌ 错误: {e.format_message() if hasattr(e, 'format_message') else str(e)}", err=True)
        sys.exit(1)
    except click.ClickException as e:
        click.echo(f"❌ 错误: {e.message}", err=True)
        if hasattr(e, 'hint') and e.hint:
            click.echo(f"💡 提示: {e.hint}", err=True)
        sys.exit(1)
    except KeyboardInterrupt:
        click.echo("\n⚠ 操作已取消", err=True)
        sys.exit(130)
    except Exception as e:
        click.echo(f"❌ 未知错误: {str(e)}", err=True)
        click.echo("💡 如果问题持续存在，请查看 TROUBLESHOOTING.md 或提交问题反馈", err=True)
        sys.exit(1)


if __name__ == '__main__':
    main()