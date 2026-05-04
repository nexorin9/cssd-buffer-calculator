# CSSD器械包缓冲库存计算器

用排队论 M/M/c 模型模拟手术到达率与消毒服务率，帮助消毒供应室（CSSD）计算安全缓冲库存。

## 功能特性

本工具提供以下功能：

### 核心仿真功能
- **M/M/c排队仿真**：基于泊松到达和指数服务的多服务台排队模型
- **缓冲库存计算**：根据95%分位数队长计算建议缓冲库存
- **稳态检测**：自动检测预热期和稳态，排除仿真初始不稳定数据
- **置信区间**：支持多次重仿真和Bootstrap法计算结果置信区间

### 分析与优化
- **多场景对比**：并行运行多组参数仿真，对比不同配置效果
- **最优锅数分析**：自动寻找利用率在70%-85%区间的最优消毒锅数量
- **盈亏平衡点分析**：计算系统达到100%利用率的临界到达率
- **季节性调整**：根据月度手术量波动系数调整库存建议

### 可视化与报告
- **ASCII可视化**：终端友好的队列时间线、利用率条、库存对比图、季节系数雷达图
- **风险预警**：利用率超载、延误概率、应急阈值三级预警
- **多格式导出**：支持JSON、CSV、文本报告导出

### 配置与数据
- **YAML配置管理**：可配置的仿真参数、阈值设置
- **CSV数据导入**：支持历史手术量和CSSD配置导入
- **预置模板**：三甲医院、社区医院、专科医院等多种配置模板

### CLI命令列表

| 命令 | 说明 |
|------|------|
| `simulate` | 运行M/M/c排队仿真 |
| `import-data` | 导入历史手术量和CSSD配置 |
| `recommend` | 基于已导入数据生成库存建议 |
| `report` | 生成完整分析报告（含可视化） |
| `interactive` | 交互式参数输入模式 |
| `scenario` | 多场景对比分析 |

全局选项：`--verbose/-v`（详细日志）、`--output-file/-o`（输出到文件）

## 安装依赖

```bash
pip install -r requirements.txt
```

## 快速演示

运行完整演示流程（导入数据 → 仿真 → 生成报告 → 导出）：

```bash
bash demo.sh
```

演示内容包括：
1. 导入历史手术量和CSSD配置数据
2. 运行M/M/c排队仿真
3. 基于数据生成库存建议
4. 生成完整分析报告（含ASCII可视化）
5. 导出仿真结果为JSON
6. 多场景对比分析
7. 使用预置配置快速运行

## 使用示例

### 场景一：快速仿真（直接指定参数）

不导入历史数据，直接用命令行参数运行仿真：

```bash
cssd-buffer simulate --days 30 --arrival-rate 0.3 --service-rate 0.05 --servers 3
```

参数说明：
- `--days`：仿真天数，建议至少14天
- `--arrival-rate`：到达率λ（每分钟到达的器械包数）
- `--service-rate`：服务率μ（每分钟完成的器械包数）
- `--servers`：消毒锅数量（服务台数量c）

### 场景二：导入历史数据后仿真

从CSV文件导入历史手术量和CSSD配置，再运行仿真：

```bash
# 导入数据
cssd-buffer import-data \
  --surgery-file data/sample_surgery_daily.csv \
  --cssd-file data/sample_cssd_config.csv

# 基于导入数据运行仿真
cssd-buffer simulate

# 生成库存建议
cssd-buffer recommend --current-stock 50 --month 4
```

### 场景三：生成完整报告（含可视化）

```bash
# 生成文本报告
cssd-buffer report --format text

# 生成表格报告
cssd-buffer report --format table

# 生成带可视化的报告
cssd-buffer report --format table --visual
```

### 场景四：多场景对比

```bash
# 通过CSV文件定义多场景
cssd-buffer scenario --scenarios-file data/sample_scenarios.csv

# 命令行参数组合对比
cssd-buffer scenario \
  --arrival-rates 0.2 0.3 0.4 \
  --service-rate 0.05 \
  --servers 2 3 4 5
```

### 场景五：优化分析

```bash
# 寻找最优锅数配置（利用率在70%-85%）
cssd-buffer scenario \
  --arrival-rate 0.3 \
  --service-rate 0.05 \
  --find-optimal

# 寻找盈亏平衡点
cssd-buffer scenario \
  --arrival-rates 0.1 0.2 0.3 \
  --service-rate 0.05 \
  --servers 3 \
  --find-breakeven
```

### 场景六：使用预置配置

```bash
# 三甲医院配置（5锅、高手术量）
cssd-buffer simulate --preset tier3 --days 30

# 社区医院配置（2锅、低手术量）
cssd-buffer simulate --preset community --days 30

# 专科医院配置（3锅、季节波动大）
cssd-buffer simulate --preset specialized --days 30
```

### 场景七：交互式输入

```bash
cssd-buffer interactive
```

交互式输入各参数（仿真天数、日均手术量、消毒锅数量、服务时间、当前库存、目标月份）。

### 场景八：结果导出

```bash
# 导出JSON格式
cssd-buffer report --export-json result.json

# 导出CSV格式
cssd-buffer report --export-csv result.csv

# 导出完整文本报告
cssd-buffer report --output-file report.txt
```

### 场景九：详细日志模式

```bash
cssd-buffer simulate --days 30 --arrival-rate 0.3 --service-rate 0.05 --servers 3 --verbose
```

`--verbose` 选项会输出仿真过程的详细日志，便于理解仿真逻辑和排查问题。

## 输出解读

### 核心指标说明

| 指标 | 含义 | 判断标准 |
|------|------|----------|
| **利用率 (ρ)** | 消毒锅实际服务时间/总时间，反映设备繁忙程度 | ρ<70%：空闲；70%-85%：正常；85%-100%：紧张；ρ≥100%：过载 |
| **延误概率** | 手术等待消毒时间超过阈值（默认10分钟）的概率 | <5%：良好；5%-15%：注意；>15%：警告 |
| **建议缓冲库存** | 基于95%分位数队长计算，确保95%情况下库存充足 | 应结合季节系数调整 |
| **季节系数** | 月度手术量相对于年平均的波动比例 | >1.0：旺季；<1.0：淡季 |

### 风险等级

仿真结果会输出风险等级评估：

| 风险等级 | 颜色标识 | 含义 |
|----------|----------|------|
| 安全 | 绿色 | 系统运行稳定，库存充足 |
| 注意 | 黄色 | 利用率偏高，建议关注 |
| 危险 | 红色 | 系统接近过载，需立即处理 |

### 应急阈值

结果报告中包含三级预警线：

- **低预警线**：库存低于此值时进入关注状态
- **中预警线**：库存低于此值时进入警告状态
- **高预警线**：库存低于此值时进入紧急状态

### 如何理解仿真结果

1. **利用率 ρ 是关键指标**：如果 ρ ≥ 85%，说明消毒服务能力紧张，需要增加消毒锅数量或优化服务流程
2. **延误概率反映服务质量**：延误概率过高说明手术等待时间过长，影响手术安排
3. **建议缓冲库存要考虑季节因素**：旺季（如春秋手术高峰期）需要更高的缓冲库存
4. **多次仿真结果可能略有不同**：由于仿真的随机性，每次运行结果可能有小幅波动，这是正常现象

## 配置文件格式

本工具使用YAML格式配置文件。复制 `config.yaml.example` 为 `config.yaml` 并修改相应参数。

### 完整配置示例

```yaml
cssd:
  # 消毒锅数量
  sterilizer_count: 3
  # 平均服务时间（分钟/批次）
  service_time_avg: 30.0
  # 服务时间标准差（分钟）
  service_time_std: 5.0

simulation:
  # 到达率 λ（每分钟到达的手术器械包数）
  arrival_rate_lambda: 0.5
  # 服务率 μ（每分钟服务完成的器械包数）
  service_rate_mu: 2.0
  # 仿真时长（天）
  simulation_duration_days: 30
  # 预热期（天），用于排除仿真初始不稳定状态
  warmup_days: 5
  # 随机种子（用于结果复现）
  random_seed: 42

buffer:
  # 建议库存的分位数
  percentile: 0.95
  # 安全系数（建议库存 = 分位数 × 安全系数）
  safety_factor: 1.2

thresholds:
  # 延误阈值（分钟），超过此时间视为延误
  delay_threshold_minutes: 10
  # 利用率警告阈值
  utilization_warning: 0.7
  # 利用率危险阈值
  utilization_danger: 0.85
```

### 配置项说明

#### cssd 节
| 配置项 | 类型 | 说明 |
|--------|------|------|
| `sterilizer_count` | int | 消毒锅数量，必须 >= 1 |
| `service_time_avg` | float | 平均服务时间（分钟/批次） |
| `service_time_std` | float | 服务时间标准差（分钟） |

#### simulation 节
| 配置项 | 类型 | 说明 |
|--------|------|------|
| `arrival_rate_lambda` | float | 到达率λ，每分钟到达的器械包数，必须 > 0 |
| `service_rate_mu` | float | 服务率μ，每分钟服务完成的器械包数，必须 > 0 |
| `simulation_duration_days` | int | 仿真天数，建议至少14天 |
| `warmup_days` | int | 预热期天数，排除仿真初始不稳定状态 |
| `random_seed` | int | 随机种子，用于结果复现 |

#### buffer 节
| 配置项 | 类型 | 说明 |
|--------|------|------|
| `percentile` | float | 建议库存的分位数，默认0.95表示95%置信 |
| `safety_factor` | float | 安全系数，默认1.2 |

#### thresholds 节
| 配置项 | 类型 | 说明 |
|--------|------|------|
| `delay_threshold_minutes` | float | 延误阈值（分钟） |
| `utilization_warning` | float | 利用率警告阈值，默认0.7 |
| `utilization_danger` | float | 利用率危险阈值，默认0.85 |

### CSV数据格式

#### 历史手术量CSV

CSV文件需包含 `date`（日期）和 `count` 或 `surgery_count`（手术量）列：

```csv
date,count
2024-01-01,18
2024-01-02,22
2024-01-03,15
...
```

也支持中文列名 `日期` 和 `手术量`。

#### CSSD配置CSV

CSV文件需包含 `sterilizer_count`（消毒锅数量）和 `service_time_avg`（平均服务时间）列：

```csv
sterilizer_count,service_time_avg
3,30.0
```

也支持中文列名 `消毒锅数量` 和 `平均服务时间`。

## 目录结构

```
cssd-buffer-calculator/
├── src/                    # 源代码
│   ├── models.py           # 数据模型
│   ├── data_loader.py      # 数据导入
│   ├── simulator.py        # 排队论仿真引擎
│   ├── buffer_calculator.py # 缓冲库存计算
│   ├── report_generator.py # 报告生成
│   ├── visualizer.py       # ASCII可视化
│   ├── cli.py              # 命令行入口
│   └── ...
├── data/                   # 示例数据
│   ├── sample_surgery_daily.csv
│   └── sample_cssd_config.csv
├── tests/                  # 单元测试
├── docs/                   # 文档
├── requirements.txt
└── README.md
```

## 适用场景

- 消毒供应室（CSSD）护士长计算安全库存
- 手术室管理者评估消毒服务能力
- 医院运营分析人员做资源规划

---

## 支持作者

如果您觉得这个项目对您有帮助，欢迎打赏支持！
Wechat:gdgdmp
![Buy Me a Coffee](buymeacoffee.png)

**Buy me a coffee (crypto)**

| 币种 | 地址 |
|------|------|
| BTC | `bc1qc0f5tv577z7yt59tw8sqaq3tey98xehy32frzd` |
| ETH / USDT | `0x3b7b6c47491e4778157f0756102f134d05070704` |
| SOL | `6Xuk373zc6x6XWcAAuqvbWW92zabJdCmN3CSwpsVM6sd` |
