"""
可视化模块（ASCII图）
生成ASCII队列状态图和趋势图
"""

from typing import List, Dict, Tuple, Optional
from src.simulator import QueueEvent


def plot_queue_timeline(events: List[QueueEvent], width: int = 60) -> str:
    """
    生成ASCII队列长度时间线

    Args:
        events: 队列事件列表
        width: 图表宽度（默认60字符）

    Returns:
        ASCII时间线图字符串
    """
    if not events:
        return "无事件数据"

    # 收集队列长度历史
    time_points = []
    queue_lengths = []

    for e in events:
        if e.event_type in ("arrival", "service_start", "service_complete"):
            time_points.append(e.timestamp)
            queue_lengths.append(e.queue_length)

    if not time_points:
        return "无有效事件数据"

    # 时间归一化到[0, width]范围
    min_time = min(time_points)
    max_time = max(time_points)
    time_range = max_time - min_time if max_time > min_time else 1

    # 生成时间线图
    # 初始化字符网格 (height行 x width列)
    max_queue = max(queue_lengths) if queue_lengths else 1
    height = min(max_queue + 1, 10)  # 最多10行

    grid = [[" " for _ in range(width)] for _ in range(height)]

    # 绘制数据点
    for timestamp, q_len in zip(time_points, queue_lengths):
        col = int((timestamp - min_time) / time_range * (width - 1))
        row = height - 1 - min(q_len, height - 1)
        grid[row][col] = "█"

    # 转换为字符串
    lines = []
    lines.append("队列长度时间线")
    lines.append("-" * width)

    # Y轴标签
    for row in range(height):
        q_val = height - 1 - row
        label = f"{q_val:3d} │" if row < height - 1 else "    ├"
        lines.append(label + "".join(grid[row]) + "┤")

    lines.append("    └" + "─" * width + "┘")
    lines.append(f"    {min_time:>10.1f}分钟{'':>{width - 25}} {max_time:>10.1f}分钟")

    # 添加图例
    lines.append(f"\n  █ = 队列长度 (共{len(events)}个事件, 最大队列:{max_queue})")

    return "\n".join(lines)


def plot_utilization_bar(utilization_rate: float, width: int = 40) -> str:
    """
    生成利用率进度条（颜色标注）

    Args:
        utilization_rate: 利用率 (0.0 - 1.0+)
        width: 进度条宽度（默认40字符）

    Returns:
        ASCII进度条字符串
    """
    # 根据利用率选择颜色/字符
    if utilization_rate < 0.7:
        bar_color = "绿"
        fill_char = "█"
        empty_char = "░"
        status = "安全"
    elif utilization_rate < 0.85:
        bar_color = "黄"
        fill_char = "▓"
        empty_char = "░"
        status = "注意"
    else:
        bar_color = "红"
        fill_char = "█"
        empty_char = "░"
        status = "危险"

    # 计算填充宽度（但允许超过100%显示）
    fill_width = min(int(utilization_rate * width), width + 5)

    # 构建进度条
    bar = fill_char * fill_width + empty_char * (width - fill_width)

    lines = []
    lines.append("消毒锅利用率")
    lines.append("-" * (width + 10))

    # 100%标记线
    marker = " " * (width - 1) + "│"
    lines.append(f"  0% {bar} 100%+")
    lines.append(f"       {marker} {utilization_rate:.1%}")

    # 状态说明
    status_map = {"安全": "✓ 系统运行平稳", "注意": "⚠ 需要关注", "危险": "✗ 产能紧张"}
    lines.append(f"\n  状态: {status_map.get(status, status)} ({bar_color}区)")

    # 分段标注
    if utilization_rate >= 1.0:
        lines.append(f"  警告: 利用率超过100%，系统过载！")
    elif utilization_rate >= 0.85:
        lines.append(f"  提示: 建议增加消毒锅或优化服务流程")

    return "\n".join(lines)


def plot_buffer_comparison(current: int, recommended: int, max_val: Optional[int] = None) -> str:
    """
    当前库存vs建议库存对比条

    Args:
        current: 当前库存
        recommended: 建议库存
        max_val: 最大刻度值（默认取current和recommended中的较大值*1.2）

    Returns:
        ASCII对比条字符串
    """
    if max_val is None:
        max_val = max(current, recommended) * 12 // 10  # 预留20%空间

    if max_val <= 0:
        max_val = 100

    width = 50  # 对比条宽度

    current_width = min(int(current / max_val * width), width)
    recommended_width = min(int(recommended / max_val * width), width)

    lines = []
    lines.append("库存对比")
    lines.append("-" * (width + 15))

    # 当前库存条
    current_bar = "█" * current_width + " " * (width - current_width)
    lines.append(f"当前库存 {current:>5d} │{current_bar}│")

    # 建议库存标记线
    recommended_bar = " " * recommended_width + "▼" + " " * (width - recommended_width - 1)
    lines.append(f"建议库存 {recommended:>5d} │{recommended_bar}│")

    # 刻度
    padding = '' if width <= 12 else ' ' * (width - 12)
    lines.append(f"             0{padding}{max_val}")

    # 充足性判断
    if current >= recommended:
        lines.append("\n  ✓ 当前库存充足，满足建议要求")
        shortage = 0
    else:
        shortage = recommended - current
        lines.append(f"\n  ✗ 库存不足，缺少 {shortage} 个器械包")

    return "\n".join(lines)


def plot_seasonal_factors(factors_dict: Dict[int, float], width: int = 40) -> str:
    """
    生成月度季节系数雷达图（ASCII）

    Args:
        factors_dict: 月份到季节系数的字典 {month: factor}
        width: 图表宽度（默认40字符）

    Returns:
        ASCII雷达图字符串
    """
    if not factors_dict:
        return "无季节系数数据"

    # 月份名称
    month_names = {
        1: "一月", 2: "二月", 3: "三月", 4: "四月",
        5: "五月", 6: "六月", 7: "七月", 8: "八月",
        9: "九月", 10: "十月", 11: "十一月", 12: "十二月"
    }

    # 计算因子范围
    factors = [factors_dict.get(m, 1.0) for m in range(1, 13)]
    max_factor = max(factors) if factors else 1.5
    min_factor = min(factors) if factors else 0.5
    center = 1.0  # 中心值

    # 雷达图参数
    height = 10  # 雷达图高度

    lines = []
    lines.append("月度季节系数雷达图")
    lines.append("-" * (width + 20))

    # 找到高峰和低谷月份
    max_month = max(factors_dict.items(), key=lambda x: x[1]) if factors_dict else (1, 1.0)
    min_month = min(factors_dict.items(), key=lambda x: x[1]) if factors_dict else (1, 1.0)

    # 简化雷达图：使用柱状图展示月度对比
    # 将12个月分成2行显示
    line_len = width // 6  # 每行显示的月份数量

    lines.append("\n  月份因子分布:")
    lines.append("")

    # 上半年
    line1 = "  │"
    label1 = "  │"
    for m in range(1, 7):
        factor = factors_dict.get(m, 1.0)
        bar_len = int((factor - min_factor + 0.1) / (max_factor - min_factor + 0.2) * (line_len - 4))
        bar = "█" * max(bar_len, 1) + " "
        line1 += bar
        label1 += f"{month_names[m][:2]}:{factor:.1f} "

    lines.append(line1[:width + 5])
    lines.append(label1[:width + 5])

    # 下半年
    line2 = "  │"
    label2 = "  │"
    for m in range(7, 13):
        factor = factors_dict.get(m, 1.0)
        bar_len = int((factor - min_factor + 0.1) / (max_factor - min_factor + 0.2) * (line_len - 4))
        bar = "█" * max(bar_len, 1) + " "
        line2 += bar
        label2 += f"{month_names[m][:2]}:{factor:.1f} "

    lines.append(line2[:width + 5])
    lines.append(label2[:width + 5])

    # 刻度
    lines.append(f"\n  参考线: ───── {center:.1f} (基准)")
    lines.append(f"  高峰月: {month_names[max_month[0]]} ({max_month[1]:.2f})")
    lines.append(f"  低谷月: {month_names[min_month[0]]} ({min_month[1]:.2f})")

    # 季节提示
    avg_factor = sum(factors) / len(factors) if factors else 1.0
    if avg_factor > 1.1:
        lines.append(f"\n  整体趋势: 高峰期（平均系数 {avg_factor:.2f} > 1.1）")
    elif avg_factor < 0.9:
        lines.append(f"\n  整体趋势: 低谷期（平均系数 {avg_factor:.2f} < 0.9）")
    else:
        lines.append(f"\n  整体趋势: 正常（平均系数 {avg_factor:.2f}）")

    return "\n".join(lines)


def plot_multi_scenario_comparison(scenarios: List[Dict], width: int = 50) -> str:
    """
    多场景对比图

    Args:
        scenarios: 场景列表，每个场景包含 name, utilization, buffer, prob_delay
        width: 图表宽度

    Returns:
        ASCII对比图字符串
    """
    if not scenarios:
        return "无场景数据"

    lines = []
    lines.append("多场景对比")
    lines.append("=" * (width + 15))

    # 找出最差指标
    max_util = max(s.get("utilization", 0) for s in scenarios)
    max_buffer = max(s.get("buffer", 0) for s in scenarios)
    max_delay = max(s.get("prob_delay", 0) for s in scenarios)

    max_val = max(max_util, max_buffer / max_buffer if max_buffer > 0 else 0, max_delay) if max_util > 0 else 1

    for i, scenario in enumerate(scenarios):
        name = scenario.get("name", f"场景{i + 1}")
        util = scenario.get("utilization", 0)
        buffer = scenario.get("buffer", 0)
        delay = scenario.get("prob_delay", 0)

        # 利用率条
        util_width = int(util / max_val * (width // 3)) if max_val > 0 else 0
        util_bar = "█" * util_width + " " * (width // 3 - util_width)

        # 延误条
        delay_width = int(delay / max_val * (width // 3)) if max_val > 0 else 0
        delay_bar = "▓" * delay_width + " " * (width // 3 - delay_width)

        lines.append(f"\n{name}:")
        lines.append(f"  利用率  {util_bar} {util:.1%}")
        lines.append(f"  延误率  {delay_bar} {delay:.1%}")
        lines.append(f"  建议库存 {buffer:>4d} 个")

    return "\n".join(lines)


def plot_hourly_distribution(hourly_data: List[float], width: int = 60) -> str:
    """
    生成每小时分布图（用于展示一天内手术分布）

    Args:
        hourly_data: 24小时数据列表
        width: 图表宽度

    Returns:
        ASCII柱状图字符串
    """
    if not hourly_data or len(hourly_data) != 24:
        return "无小时数据（需要24小时数据）"

    max_val = max(hourly_data) if hourly_data else 1
    bar_width = width // 24

    lines = []
    lines.append("24小时手术分布")
    lines.append("-" * (width + 10))

    # 找到峰值小时
    peak_hour = hourly_data.index(max_val) if max_val > 0 else 0

    # 绘制柱状图（从上往下，最后一行是小时标签）
    for row in range(5, -1, -1):
        threshold = (row / 5) * max_val
        line = f"{threshold:>5.1f} │"
        for h in range(24):
            val = hourly_data[h]
            if val >= threshold:
                # 峰值小时用特殊标记
                if h == peak_hour:
                    line += "█"
                else:
                    line += "▓"
            else:
                line += " "
        lines.append(line)

    # X轴
    lines.append("        └" + "─" * 24 + "┘")
    lines.append("         0  3  6  9  12 15 18 21 24")
    lines.append(f"\n  峰值小时: {peak_hour}:00 - {peak_hour + 1}:00 ({max_val:.1f}台手术)")

    return "\n".join(lines)


if __name__ == "__main__":
    # 简单自测
    print("=== 队列时间线测试 ===")
    print("需要传入真实事件数据，跳过自测")

    print("\n=== 利用率进度条测试 ===")
    print(plot_utilization_bar(0.75))
    print("\n" + plot_utilization_bar(0.88))
    print("\n" + plot_utilization_bar(1.05))

    print("\n=== 库存对比测试 ===")
    print(plot_buffer_comparison(50, 80))
    print("\n" + plot_buffer_comparison(100, 80))

    print("\n=== 季节系数雷达图测试 ===")
    test_factors = {1: 0.8, 2: 0.85, 3: 1.0, 4: 1.1, 5: 1.2, 6: 1.3,
                    7: 1.4, 8: 1.35, 9: 1.2, 10: 1.1, 11: 0.9, 12: 0.75}
    print(plot_seasonal_factors(test_factors))
