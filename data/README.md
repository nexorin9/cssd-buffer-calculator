# 示例数据文件说明

本目录包含用于演示和测试 CSSD器械包缓冲库存计算器的示例数据文件。

## 文件列表

### 1. sample_surgery_daily.csv
历史每日手术量数据（90天）

**文件格式：**
- `date`：日期，格式 YYYY-MM-DD
- `surgery_count`：当日手术量（整数）

**数据特征：**
- 共90天数据，覆盖2024年1月-3月
- 日均约16台手术
- 周末（周六、周日）手术量较低（约6-9台）
- 工作日手术量较高（约14-24台）
- 包含真实波动（±20%）

**使用示例：**
```bash
cssd-buffer import-data --surgery-file data/sample_surgery_daily.csv
```

### 2. sample_cssd_config.csv
CSSD（消毒供应中心）配置参数

**文件格式：**
- `sterilizer_count`：消毒锅数量（整数）
- `service_time_avg`：平均服务时间/批次（分钟，浮点数）
- `service_time_std`：服务时间标准差（分钟，浮点数）

**数据说明：**
- 3台消毒锅
- 平均每批次服务时间30分钟
- 标准差5分钟

**使用示例：**
```bash
cssd-buffer import-data --cssd-file data/sample_cssd_config.csv
```

### 3. sample_config.yaml
完整的仿真配置文件（YAML格式）

**配置节说明：**

| 配置节 | 参数 | 说明 |
|--------|------|------|
| cssd | sterilizer_count | 消毒锅数量 |
| cssd | service_time_avg | 平均服务时间（分钟/批次） |
| cssd | service_time_std | 服务时间标准差（分钟） |
| simulation | arrival_rate_lambda | 到达率 λ（每分钟到达器械包数） |
| simulation | service_rate_mu | 服务率 μ（每分钟完成器械包数） |
| simulation | simulation_duration_days | 仿真时长（天） |
| simulation | warmup_days | 预热期（天） |
| simulation | random_seed | 随机种子（用于复现） |
| buffer | percentile | 建议库存分位数 |
| buffer | safety_factor | 安全系数 |
| thresholds | delay_threshold_minutes | 延误阈值（分钟） |
| thresholds | utilization_warning | 利用率警告阈值 |
| thresholds | utilization_danger | 利用率危险阈值 |

**使用示例：**
```bash
# 使用完整配置运行仿真
cssd-buffer simulate --config data/sample_config.yaml

# 或分步导入数据后运行
cssd-buffer import-data \
  --surgery-file data/sample_surgery_daily.csv \
  --cssd-file data/sample_cssd_config.csv
cssd-buffer simulate
cssd-buffer recommend
```

## 数据生成说明

示例数据基于以下假设生成：
- 某三甲医院手术室日均手术量约16台
- CSSD配置3台消毒锅
- 每批次消毒服务时间约30分钟
- 手术器械包到达服从泊松分布

如需生成更多测试数据，可使用 `generate_sample_data()` 函数：
```python
from src.data_loader import generate_sample_data
surgery_stats, cssd_config = generate_sample_data(
    days=90,
    base_daily_avg=20.0,
    sterilizer_count=3,
    service_time_avg=30.0
)
```
