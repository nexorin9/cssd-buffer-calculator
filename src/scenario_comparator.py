"""
多场景对比模块
支持多组参数并行仿真并对比分析
"""

from typing import List, Dict, Optional, Tuple
from dataclasses import dataclass

from src.models import SimulationParams, BufferResult
from src.simulator import run_simulation, set_random_seed
from src.buffer_calculator import (
    create_buffer_result_from_simulation,
    calculate_utilization_rate
)


@dataclass
class ScenarioResult:
    """单场景仿真结果"""
    params: SimulationParams
    buffer_result: BufferResult
    utilization_rate: float
    is_stable: bool


@dataclass
class OptimalServerResult:
    """最优服务台数量结果"""
    optimal_servers: int  # 最优锅数
    utilization_rate: float  # 对应利用率
    avg_queue_length: float  # 对应平均队列长度
    recommended_buffer: int  # 对应建议库存
    all_results: List[Dict]  # 所有测试方案的结果


@dataclass
class BreakEvenResult:
    """盈亏平衡点分析结果"""
    break_even_lambda: float  # 利用率=100%时的临界到达率
    utilization_at_lambda: float  # 给定到达率下的利用率
    is_overloaded: bool  # 当前是否过载


def compare_scenarios(
    scenarios: List[SimulationParams],
    verbose: bool = False
) -> List[Dict]:
    """
    并行运行多组参数仿真并对比

    Args:
        scenarios: 仿真参数列表
        verbose: 是否输出详细日志

    Returns:
        各场景对比结果的字典列表
    """
    results = []

    for i, params in enumerate(scenarios):
        if verbose:
            print(f"正在仿真场景 {i+1}/{len(scenarios)}: λ={params.arrival_rate_lambda:.4f}, "
                  f"μ={params.service_rate_mu:.4f}, c={params.num_servers_c}")

        # 检查系统稳定性
        utilization = params.utilization_rate
        is_stable = utilization < 1.0

        # 运行仿真
        simulation_result = run_simulation(params, verbose=False)

        # 对于不稳定系统（利用率>=1），记录基本信息但不计算缓冲库存
        if not is_stable:
            result = {
                "scenario_id": i + 1,
                "arrival_rate": params.arrival_rate_lambda,
                "service_rate": params.service_rate_mu,
                "num_servers": params.num_servers_c,
                "duration_days": params.simulation_duration_days,
                "utilization_rate": utilization,
                "is_stable": False,
                "avg_queue_length": float('inf'),
                "percentile_95_queue": float('inf'),
                "prob_delay": 1.0,
                "recommended_buffer": 0,
                "risk_level": "危险"
            }
        else:
            # 计算缓冲库存结果
            buffer_result = create_buffer_result_from_simulation(
                simulation_result,
                params.arrival_rate_lambda,
                params.service_rate_mu,
                params.num_servers_c
            )

            result = {
                "scenario_id": i + 1,
                "arrival_rate": params.arrival_rate_lambda,
                "service_rate": params.service_rate_mu,
                "num_servers": params.num_servers_c,
                "duration_days": params.simulation_duration_days,
                "utilization_rate": utilization,
                "is_stable": True,
                "avg_queue_length": buffer_result.avg_queue_length,
                "percentile_95_queue": buffer_result.percentile_95_queue,
                "prob_delay": buffer_result.prob_delay,
                "recommended_buffer": buffer_result.recommended_buffer,
                "risk_level": buffer_result.risk_level
            }
        results.append(result)

    return results


def find_optimal_servers(
    lambda_val: float,
    mu_val: float,
    max_servers: int = 10,
    target_utilization_min: float = 0.70,
    target_utilization_max: float = 0.85,
    seed: int = 42
) -> OptimalServerResult:
    """
    找最优锅数（利用率在70%-85%之间）

    Args:
        lambda_val: 到达率 λ
        mu_val: 服务率 μ
        max_servers: 最大测试服务台数量
        target_utilization_min: 目标利用率下限（默认70%）
        target_utilization_max: 目标利用率上限（默认85%）
        seed: 随机种子

    Returns:
        最优服务台数量结果
    """
    if lambda_val <= 0 or mu_val <= 0:
        raise ValueError("到达率和服务率必须大于0")

    set_random_seed(seed)
    all_results = []

    # 遍历不同的服务台数量
    for c in range(1, max_servers + 1):
        utilization = calculate_utilization_rate(lambda_val, mu_val, c)

        result = {
            "servers": c,
            "utilization_rate": utilization,
            "is_stable": utilization < 1.0
        }
        all_results.append(result)

        # 跳过不稳定的配置
        if utilization >= 1.0:
            continue

        # 运行仿真获取队列统计
        params = SimulationParams(
            arrival_rate_lambda=lambda_val,
            service_rate_mu=mu_val,
            num_servers_c=c,
            simulation_duration_days=30
        )

        simulation_result = run_simulation(params, verbose=False)
        buffer_result = create_buffer_result_from_simulation(
            simulation_result, lambda_val, mu_val, c
        )

        result["avg_queue_length"] = buffer_result.avg_queue_length
        result["recommended_buffer"] = buffer_result.recommended_buffer
        all_results[-1] = result

    # 找到利用率在目标范围内的最优方案
    candidates = [
        r for r in all_results
        if r.get("is_stable", False) and
        target_utilization_min <= r["utilization_rate"] <= target_utilization_max
    ]

    if candidates:
        # 选择利用率最接近目标上限的
        optimal = min(candidates, key=lambda x: abs(x["utilization_rate"] - target_utilization_max))
    else:
        # 如果没有方案在目标范围内，选择最稳定的
        stable_results = [r for r in all_results if r.get("is_stable", False)]
        if stable_results:
            optimal = min(stable_results, key=lambda x: x["utilization_rate"])
        else:
            # 全都过载，选择最后一个
            optimal = all_results[-1]

    return OptimalServerResult(
        optimal_servers=optimal["servers"],
        utilization_rate=optimal["utilization_rate"],
        avg_queue_length=optimal.get("avg_queue_length", 0.0),
        recommended_buffer=optimal.get("recommended_buffer", 0),
        all_results=all_results
    )


def find_break_even_point(
    lambda_vals: List[float],
    mu_val: float,
    c: int
) -> BreakEvenResult:
    """
    找利用率=100%的临界到达率

    Args:
        lambda_vals: 要测试的到达率列表
        mu_val: 服务率 μ
        c: 服务台数量

    Returns:
        盈亏平衡点分析结果
    """
    if mu_val <= 0 or c <= 0:
        raise ValueError("服务率和锅数必须大于0")

    # 临界到达率 = c * mu
    break_even_lambda = c * mu_val

    # 分析给定的到达率
    results = []
    for lam in lambda_vals:
        utilization = calculate_utilization_rate(lam, mu_val, c)
        results.append({
            "lambda": lam,
            "utilization": utilization,
            "is_overloaded": utilization >= 1.0
        })

    # 找到最接近临界点的
    closest = min(results, key=lambda x: abs(x["utilization"] - 1.0))

    return BreakEvenResult(
        break_even_lambda=break_even_lambda,
        utilization_at_lambda=closest["utilization"],
        is_overloaded=closest["is_overloaded"]
    )


def format_scenario_comparison_table(results: List[Dict]) -> str:
    """
    格式化场景对比表（ASCII表格）

    Args:
        results: compare_scenarios返回的结果列表

    Returns:
        格式化的表格字符串
    """
    if not results:
        return "无对比结果"

    # 表头
    header = f"{'场景':^6}|{'λ(到达率)':^12}|{'μ(服务率)':^12}|{'锅数':^6}|" \
             f"{'利用率':^8}|{'稳定性':^8}|{'平均队列':^10}|{'建议库存':^10}|{'风险等级':^8}"
    separator = "-" * len(header)

    rows = [header, separator]

    for r in results:
        stability = "稳定" if r["is_stable"] else "过载"
        row = f"{r['scenario_id']:^6}|{r['arrival_rate']:^12.4f}|{r['service_rate']:^12.4f}|" \
              f"{r['num_servers']:^6}|{r['utilization_rate']:^8.1%}|{stability:^8}|" \
              f"{r['avg_queue_length']:^10.2f}|{r['recommended_buffer']:^10}|{r['risk_level']:^8}"
        rows.append(row)

    return "\n".join(rows)


def format_optimal_servers_table(all_results: List[Dict]) -> str:
    """
    格式化最优服务台数量分析表

    Args:
        all_results: find_optimal_servers返回的all_results

    Returns:
        格式化的表格字符串
    """
    if not all_results:
        return "无分析结果"

    header = f"{'锅数':^8}|{'利用率':^10}|{'平均队列':^12}|{'建议库存':^10}|{'状态':^10}"
    separator = "-" * len(header)

    rows = [header, separator]

    for r in all_results:
        status = "过载" if not r.get("is_stable", True) else "正常"
        avg_q = r.get("avg_queue_length", "-")
        rec_buf = r.get("recommended_buffer", "-")

        if isinstance(avg_q, float):
            avg_q_str = f"{avg_q:.2f}"
        else:
            avg_q_str = str(avg_q)

        if isinstance(rec_buf, int):
            rec_buf_str = str(rec_buf)
        else:
            rec_buf_str = str(rec_buf)

        row = f"{r['servers']:^8}|{r['utilization_rate']:^10.1%}|{avg_q_str:^12}|{rec_buf_str:^10}|{status:^10}"
        rows.append(row)

    return "\n".join(rows)
