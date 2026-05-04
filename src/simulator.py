"""
SimPy排队仿真引擎
实现M/M/c排队论仿真核心逻辑
"""

import simpy
import random
from typing import List, Dict, Optional, Tuple
from dataclasses import dataclass

from src.models import SimulationParams


class SimulationParameterError(Exception):
    """仿真参数错误异常，提供友好的错误信息和解决建议"""

    def __init__(self, message: str, parameter: str = None, valid_range: str = None):
        self.parameter = parameter
        self.valid_range = valid_range
        super().__init__(message)

    def __str__(self):
        msg = super().__str__()
        if self.parameter and self.valid_range:
            msg += f"\n💡 参数 '{self.parameter}' 的有效范围: {self.valid_range}"
        return msg


def validate_simulation_params(params: SimulationParams) -> None:
    """
    验证仿真参数的有效性

    Args:
        params: 仿真参数

    Raises:
        SimulationParameterError: 参数无效时抛出
    """
    if params.arrival_rate_lambda <= 0:
        raise SimulationParameterError(
            f"到达率 λ 必须 > 0，当前值: {params.arrival_rate_lambda}",
            parameter="arrival_rate_lambda",
            valid_range="λ > 0 (例如: 0.1, 0.3, 0.5)"
        )

    if params.service_rate_mu <= 0:
        raise SimulationParameterError(
            f"服务率 μ 必须 > 0，当前值: {params.service_rate_mu}",
            parameter="service_rate_mu",
            valid_range="μ > 0 (例如: 0.03, 0.05, 0.1)"
        )

    if params.num_servers_c < 1:
        raise SimulationParameterError(
            f"服务台数量 c 必须 >= 1，当前值: {params.num_servers_c}",
            parameter="num_servers_c",
            valid_range="c >= 1 (例如: 1, 2, 3, 5)"
        )

    if params.simulation_duration_days <= 0:
        raise SimulationParameterError(
            f"仿真时长必须 > 0，当前值: {params.simulation_duration_days}",
            parameter="simulation_duration_days",
            valid_range="天数 > 0 (例如: 7, 14, 30)"
        )

    # 检查系统稳定性
    utilization_rate = params.arrival_rate_lambda / (params.num_servers_c * params.service_rate_mu)
    if utilization_rate >= 1.0:
        raise SimulationParameterError(
            f"系统不稳定！当前利用率 ρ = λ/(c×μ) = {utilization_rate:.2%} >= 100%\n"
            f"  当前参数: λ={params.arrival_rate_lambda:.4f}, μ={params.service_rate_mu:.4f}, c={params.num_servers_c}",
            parameter="utilization_rate",
            valid_range="ρ = λ/(c×μ) < 1.0 (解决: 增加c或降低λ/μ)"
        )


@dataclass
class QueueEvent:
    """队列事件记录"""
    event_type: str  # "arrival", "service_start", "service_complete"
    timestamp: float  # 事件时间（分钟）
    queue_length: int  # 事件发生时的队列长度
    wait_time: float = 0.0  # 等待时间（分钟）
    service_time: float = 0.0  # 服务时间（分钟）
    server_id: Optional[int] = None  # 服务台ID


class SimulationEnvironment:
    """仿真环境状态"""

    def __init__(self, env: simpy.Environment, num_servers: int, service_rate_mu: float):
        self.env = env
        self.num_servers = num_servers
        self.service_rate_mu = service_rate_mu
        self.queue: List[float] = []  # 等待队列（记录到达时间）
        self.servers_busy: List[bool] = [False] * num_servers
        self.events: List[QueueEvent] = []
        self.arrival_count = 0
        self.completion_count = 0
        self.total_wait_time = 0.0
        self.queue_length_history: List[Tuple[float, int]] = []  # (时间, 队列长度)

    def arrive(self, timestamp: float):
        """患者到达事件"""
        self.arrival_count += 1
        queue_len = len(self.queue)

        # 记录到达事件
        event = QueueEvent(
            event_type="arrival",
            timestamp=timestamp,
            queue_length=queue_len
        )
        self.events.append(event)
        self.queue_length_history.append((timestamp, queue_len))

        # 尝试立即开始服务
        self.start_service(timestamp)

    def start_service(self, timestamp: float):
        """尝试开始服务"""
        # 找到空闲的服务台
        for server_id in range(self.num_servers):
            if not self.servers_busy[server_id]:
                self.servers_busy[server_id] = True

                # 从队列中移除（如果队列非空）
                wait_time = 0.0
                if self.queue:
                    arrival_time = self.queue.pop(0)
                    wait_time = timestamp - arrival_time
                    self.total_wait_time += wait_time

                # 服务时间
                service_time = random.expovariate(self.service_rate_mu)

                # 记录服务开始事件
                event = QueueEvent(
                    event_type="service_start",
                    timestamp=timestamp,
                    queue_length=len(self.queue),
                    wait_time=wait_time,
                    service_time=service_time,
                    server_id=server_id
                )
                self.events.append(event)
                self.queue_length_history.append((timestamp, len(self.queue)))

                # 延迟后服务完成
                self.env.process(self._service_complete(timestamp + service_time, server_id, service_time))
                return

        # 无空闲服务台，加入等待队列
        self.queue.append(timestamp)

    def _service_complete(self, completion_time: float, server_id: int, service_time: float):
        """服务完成处理"""
        yield self.env.timeout(completion_time - self.env.now)

        self.completion_count += 1
        self.servers_busy[server_id] = False

        # 记录服务完成事件
        event = QueueEvent(
            event_type="service_complete",
            timestamp=self.env.now,
            queue_length=len(self.queue),
            service_time=service_time,
            server_id=server_id
        )
        self.events.append(event)
        self.queue_length_history.append((self.env.now, len(self.queue)))

        # 尝试为队列中的下一位患者服务
        if self.queue:
            self.start_service(self.env.now)


def run_simulation(params: SimulationParams, num_servers: Optional[int] = None,
                   random_seed: Optional[int] = None,
                   verbose: bool = False) -> Dict:
    """
    运行M/M/c排队论仿真

    Args:
        params: 仿真参数
        num_servers: 服务台数量（覆盖params.num_servers_c）
        random_seed: 随机种子（确保可复现）
        verbose: 是否输出详细日志

    Returns:
        包含事件历史和统计结果的字典

    Raises:
        SimulationParameterError: 参数无效时抛出
    """
    # 验证参数
    validate_simulation_params(params)

    if random_seed is not None:
        random.seed(random_seed)

    if num_servers is None:
        num_servers = params.num_servers_c

    duration_minutes = params.simulation_duration_days * 24 * 60  # 转换为分钟

    # 创建SimPy环境
    env = simpy.Environment()

    # 创建仿真环境状态
    sim_state = SimulationEnvironment(env, num_servers, params.service_rate_mu)

    # 患者到达生成器（作为SimPy进程）
    def patient_generator():
        """生成患者到达（泊松过程）"""
        elapsed = 0.0
        while elapsed < duration_minutes:
            # 到达间隔时间服从指数分布
            interarrival = random.expovariate(params.arrival_rate_lambda)
            elapsed += interarrival
            if elapsed > duration_minutes:
                break
            sim_state.arrive(elapsed)
            yield env.timeout(interarrival)

    env.process(patient_generator())

    # 运行仿真
    env.run(until=duration_minutes)

    if verbose:
        print(f"仿真完成: {duration_minutes:.0f}分钟")
        print(f"到达患者数: {sim_state.arrival_count}")
        print(f"完成服务数: {sim_state.completion_count}")
        print(f"最终队列长度: {len(sim_state.queue)}")

    # 自动检测预热期
    from src.steady_state_detector import auto_warmup
    detected_warmup = auto_warmup(sim_state.events)

    return {
        "events": sim_state.events,
        "queue_length_history": sim_state.queue_length_history,
        "arrival_count": sim_state.arrival_count,
        "completion_count": sim_state.completion_count,
        "final_queue_length": len(sim_state.queue),
        "total_wait_time": sim_state.total_wait_time,
        "simulation_duration_minutes": duration_minutes,
        "num_servers": num_servers,
        "params": params,
        "detected_warmup_minutes": detected_warmup
    }


def calculate_queue_statistics(events: List[QueueEvent], warmup_days: float = 0.0,
                               warmup_minutes: Optional[float] = None) -> Dict:
    """
    计算预热期后的排队统计

    Args:
        events: 事件列表
        warmup_days: 预热期（天）
        warmup_minutes: 预热期（分钟），优先于warmup_days

    Returns:
        统计结果字典
    """
    if warmup_minutes is None:
        warmup_minutes = warmup_days * 24 * 60

    # 过滤预热期后的事件
    post_warmup_events = [e for e in events if e.timestamp >= warmup_minutes]

    if not post_warmup_events:
        return {
            "avg_queue_length": 0.0,
            "max_queue_length": 0,
            "percentile_95_queue": 0.0,
            "total_arrivals": 0,
            "total_completions": 0,
            "avg_wait_time": 0.0,
            "max_wait_time": 0.0
        }

    # 收集队列长度样本（从service_start事件）
    service_start_events = [e for e in post_warmup_events if e.event_type == "service_start"]

    queue_lengths = [e.queue_length for e in service_start_events]
    wait_times = [e.wait_time for e in service_start_events if e.wait_time > 0]

    # 计算统计量
    avg_queue = sum(queue_lengths) / len(queue_lengths) if queue_lengths else 0.0
    max_queue = max(queue_lengths) if queue_lengths else 0
    sorted_lengths = sorted(queue_lengths)
    percentile_95_idx = int(len(sorted_lengths) * 0.95)
    percentile_95_queue = float(sorted_lengths[percentile_95_idx]) if sorted_lengths else 0.0

    avg_wait = sum(wait_times) / len(wait_times) if wait_times else 0.0
    max_wait = max(wait_times) if wait_times else 0.0

    arrivals = len([e for e in post_warmup_events if e.event_type == "arrival"])
    completions = len([e for e in post_warmup_events if e.event_type == "service_complete"])

    return {
        "avg_queue_length": round(avg_queue, 2),
        "max_queue_length": max_queue,
        "percentile_95_queue": percentile_95_queue,
        "total_arrivals": arrivals,
        "total_completions": completions,
        "avg_wait_time": round(avg_wait, 2),
        "max_wait_time": round(max_wait, 2),
        "warmup_minutes": warmup_minutes
    }


def calculate_prob_delay(events: List[QueueEvent], threshold_minutes: float = 10.0,
                          warmup_minutes: float = 0.0) -> float:
    """
    计算延误概率（等待时间超过阈值的概率）

    Args:
        events: 事件列表
        threshold_minutes: 延误阈值（分钟）
        warmup_minutes: 预热期（分钟）

    Returns:
        延误概率 (0.0 - 1.0)
    """
    # 过滤预热期后的service_start事件
    post_warmup = [e for e in events if e.timestamp >= warmup_minutes and e.event_type == "service_start"]

    if not post_warmup:
        return 0.0

    # 统计等待时间超过阈值的比例
    delayed = sum(1 for e in post_warmup if e.wait_time > threshold_minutes)
    return delayed / len(post_warmup)


def set_random_seed(seed: int):
    """设置全局随机种子以确保仿真可复现"""
    random.seed(seed)
