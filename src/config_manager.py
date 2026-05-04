"""
配置管理模块
支持YAML配置文件读写
"""

import os
from typing import Dict, Any, List, Optional

import yaml

from .models import ValidationError


class ConfigError(Exception):
    """配置异常"""
    pass


def load_config(config_path: str) -> Dict[str, Any]:
    """
    加载YAML配置文件

    Args:
        config_path: YAML配置文件路径

    Returns:
        配置字典

    Raises:
        ConfigError: 文件不存在或格式错误
    """
    if not os.path.exists(config_path):
        raise ConfigError(f"配置文件不存在: {config_path}")

    try:
        with open(config_path, 'r', encoding='utf-8') as f:
            config = yaml.safe_load(f)
    except yaml.YAMLError as e:
        raise ConfigError(f"YAML格式错误: {e}")
    except UnicodeDecodeError:
        try:
            with open(config_path, 'r', encoding='gbk') as f:
                config = yaml.safe_load(f)
        except Exception as e:
            raise ConfigError(f"文件读取失败: {e}")

    if config is None:
        raise ConfigError("配置文件为空")

    return config


def save_config(config: Dict[str, Any], config_path: str) -> None:
    """
    保存配置到YAML文件

    Args:
        config: 配置字典
        config_path: 保存路径

    Raises:
        ConfigError: 保存失败
    """
    try:
        # 确保目录存在
        parent_dir = os.path.dirname(config_path)
        if parent_dir and not os.path.exists(parent_dir):
            os.makedirs(parent_dir)

        with open(config_path, 'w', encoding='utf-8') as f:
            yaml.safe_dump(config, f, allow_unicode=True, sort_keys=False, default_flow_style=False)
    except Exception as e:
        raise ConfigError(f"保存配置文件失败: {e}")


def get_default_config() -> Dict[str, Any]:
    """
    返回默认配置

    Returns:
        默认配置字典
    """
    return {
        'cssd': {
            'sterilizer_count': 3,
            'service_time_avg': 30.0,
            'service_time_std': 5.0
        },
        'simulation': {
            'arrival_rate_lambda': 0.5,
            'service_rate_mu': 2.0,
            'simulation_duration_days': 30,
            'warmup_days': 5,
            'random_seed': 42
        },
        'buffer': {
            'percentile': 0.95,
            'safety_factor': 1.2
        },
        'thresholds': {
            'delay_threshold_minutes': 10,
            'utilization_warning': 0.7,
            'utilization_danger': 0.85
        }
    }


def validate_config(config: Dict[str, Any]) -> List[str]:
    """
    校验配置参数合法性

    Args:
        config: 配置字典

    Returns:
        错误信息列表，空列表表示校验通过
    """
    errors = []

    # 校验 cssd 配置
    if 'cssd' not in config:
        errors.append("缺少 'cssd' 配置节")
    else:
        cssd = config['cssd']

        if 'sterilizer_count' not in cssd:
            errors.append("缺少 cssd.sterilizer_count")
        elif not isinstance(cssd['sterilizer_count'], int) or cssd['sterilizer_count'] < 1:
            errors.append("cssd.sterilizer_count 必须为 >= 1 的整数")

        if 'service_time_avg' not in cssd:
            errors.append("缺少 cssd.service_time_avg")
        elif cssd['service_time_avg'] <= 0:
            errors.append("cssd.service_time_avg 必须 > 0")

        if 'service_time_std' in cssd and cssd['service_time_std'] < 0:
            errors.append("cssd.service_time_std 必须 >= 0")

    # 校验 simulation 配置
    if 'simulation' not in config:
        errors.append("缺少 'simulation' 配置节")
    else:
        sim = config['simulation']

        if 'arrival_rate_lambda' in sim and sim['arrival_rate_lambda'] <= 0:
            errors.append("simulation.arrival_rate_lambda 必须 > 0")

        if 'service_rate_mu' in sim and sim['service_rate_mu'] <= 0:
            errors.append("simulation.service_rate_mu 必须 > 0")

        if 'simulation_duration_days' in sim and sim['simulation_duration_days'] <= 0:
            errors.append("simulation.simulation_duration_days 必须 > 0")

        if 'warmup_days' in sim and sim['warmup_days'] < 0:
            errors.append("simulation.warmup_days 必须 >= 0")

        if 'random_seed' in sim and not isinstance(sim['random_seed'], int):
            errors.append("simulation.random_seed 必须为整数")

    # 校验 buffer 配置
    if 'buffer' in config:
        buf = config['buffer']

        if 'percentile' in buf:
            if not (0 < buf['percentile'] < 1):
                errors.append("buffer.percentile 必须在 (0, 1) 范围内")

        if 'safety_factor' in buf and buf['safety_factor'] <= 0:
            errors.append("buffer.safety_factor 必须 > 0")

    # 校验 thresholds 配置
    if 'thresholds' in config:
        thresh = config['thresholds']

        if 'delay_threshold_minutes' in thresh and thresh['delay_threshold_minutes'] <= 0:
            errors.append("thresholds.delay_threshold_minutes 必须 > 0")

        if 'utilization_warning' in thresh:
            if not (0 < thresh['utilization_warning'] < 1):
                errors.append("thresholds.utilization_warning 必须在 (0, 1) 范围内")

        if 'utilization_danger' in thresh:
            if not (0 < thresh['utilization_danger'] < 1):
                errors.append("thresholds.utilization_danger 必须在 (0, 1) 范围内")

        if 'utilization_warning' in thresh and 'utilization_danger' in thresh:
            if thresh['utilization_warning'] >= thresh['utilization_danger']:
                errors.append("thresholds.utilization_warning 必须 < thresholds.utilization_danger")

    return errors
