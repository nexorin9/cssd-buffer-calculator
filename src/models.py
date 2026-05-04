"""
数据模型定义模块
定义核心数据类：SurgeryStats、CssdConfig、SimulationParams、BufferResult
"""

from dataclasses import dataclass, field
from typing import List, Optional, Dict
import math


class ValidationError(Exception):
    """数据验证异常"""
    pass


@dataclass
class SurgeryStats:
    """历史手术统计数据"""
    daily_avg: float  # 日均手术量
    monthly_distribution: Dict[int, float] = field(default_factory=dict)  # 月度分布系数 {月份: 系数}
    seasonal_factors: Dict[int, float] = field(default_factory=dict)  # 季节系数 {月份: 系数}

    def __post_init__(self):
        if self.daily_avg <= 0:
            raise ValidationError("日均手术量必须大于0")

    def get_monthly_factor(self, month: int) -> float:
        """获取指定月份的系数（默认为1.0）"""
        return self.monthly_distribution.get(month, 1.0)

    def get_seasonal_factor(self, month: int) -> float:
        """获取指定季节系数（默认为1.0）"""
        return self.seasonal_factors.get(month, 1.0)


@dataclass
class CssdConfig:
    """CSSD（消毒供应室）配置参数"""
    sterilizer_count: int  # 消毒锅数量
    service_time_avg: float  # 平均服务时间（分钟）
    service_time_std: float = 5.0  # 服务时间标准差（分钟）

    def __post_init__(self):
        if self.sterilizer_count < 1:
            raise ValidationError("消毒锅数量必须>=1")
        if self.service_time_avg <= 0:
            raise ValidationError("平均服务时间必须>0")
        if self.service_time_std < 0:
            raise ValidationError("服务时间标准差必须>=0")

    @property
    def service_rate(self) -> float:
        """计算服务率 μ（每分钟服务完成的器械包数）"""
        return 1.0 / self.service_time_avg if self.service_time_avg > 0 else float('inf')


@dataclass
class SimulationParams:
    """仿真参数"""
    arrival_rate_lambda: float  # 到达率 λ（每分钟到达的手术数）
    service_rate_mu: float  # 服务率 μ（每分钟服务完成的器械包数）
    num_servers_c: int  # 服务台数量 c（消毒锅数量）
    simulation_duration_days: int  # 仿真时长（天）

    def __post_init__(self):
        if self.arrival_rate_lambda <= 0:
            raise ValidationError("到达率λ必须>0")
        if self.service_rate_mu <= 0:
            raise ValidationError("服务率μ必须>0")
        if self.num_servers_c < 1:
            raise ValidationError("服务台数量c必须>=1")
        if self.simulation_duration_days <= 0:
            raise ValidationError("仿真时长必须>0")

    @property
    def utilization_rate(self) -> float:
        """计算利用率 ρ = λ / (c * μ)"""
        return self.arrival_rate_lambda / (self.num_servers_c * self.service_rate_mu)

    @property
    def is_stable(self) -> bool:
        """系统是否稳定（ρ < 1）"""
        return self.utilization_rate < 1.0

    @property
    def traffic_intensity(self) -> float:
        """计算业务强度 a = λ / μ"""
        return self.arrival_rate_lambda / self.service_rate_mu


@dataclass
class BufferResult:
    """缓冲库存计算结果"""
    avg_queue_length: float  # 平均排队长度
    prob_delay: float  # 延误概率（等待超过阈值的概率）
    recommended_buffer: int  # 建议缓冲库存
    utilization_rate: float  # 利用率
    percentile_95_queue: float  # 95%分位排队长度

    def __post_init__(self):
        if self.utilization_rate < 0 or self.utilization_rate > 1:
            raise ValidationError("利用率必须在0到1之间")
        if self.recommended_buffer < 0:
            raise ValidationError("建议库存不能为负")

    @property
    def risk_level(self) -> str:
        """评估风险等级"""
        if self.utilization_rate < 0.7:
            return "安全"
        elif self.utilization_rate < 0.85:
            return "注意"
        else:
            return "危险"

    def to_dict(self) -> Dict:
        """转换为字典格式"""
        return {
            "avg_queue_length": round(self.avg_queue_length, 2),
            "prob_delay": round(self.prob_delay, 4),
            "recommended_buffer": self.recommended_buffer,
            "utilization_rate": round(self.utilization_rate, 4),
            "percentile_95_queue": round(self.percentile_95_queue, 2),
            "risk_level": self.risk_level
        }
