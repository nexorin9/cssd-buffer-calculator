# 故障排查指南

本文档收录 CSSD器械包缓冲库存计算器 的常见问题与解决方案。

---

## 目录

- [仿真结果类](#仿真结果类)
- [数据导入类](#数据导入类)
- [性能与稳定性类](#性能与稳定性类)
- [配置与参数类](#配置与参数类)

---

## 仿真结果类

### Q1: 利用率 > 1（ρ > 1）是什么意思？

**现象**：
```
利用率: 1.35
```

**含义**：系统处于超载状态。到达率 λ 大于服务能力 c×μ，手术器械包在队列中不断积压，永远无法清空。

**排查步骤**：
1. 检查 `--arrival-rate` 参数是否设置过高
2. 检查 `--servers`（消毒锅数量）是否足够
3. 检查 `--service-rate` 是否合理（每分钟能处理多少包）

**解决方案**：
```bash
# 方案1：增加消毒锅数量
cssd-buffer simulate --arrival-rate 20 --service-rate 2 --servers 5

# 方案2：降低到达率假设（评估业务量是否超标）
cssd-buffer simulate --arrival-rate 15 --service-rate 2 --servers 3
```

**理论背景**：利用率 ρ = λ / (c × μ)。ρ > 1 表示 λ > c × μ，系统不可稳定运行。

---

### Q2: 建议缓冲库存是负数或零

**现象**：
```
建议缓冲库存: 0
```

**排查步骤**：
1. 仿真天数是否太短（< 7天）？
2. 到达率是否过低（接近于0）？
3. 是否所有器械包都能立即被服务（队列始终为空）？

**解决方案**：
```bash
# 增加仿真天数，获得更稳定的统计
cssd-buffer simulate --days 90 --arrival-rate 20 --service-rate 2 --servers 3

# 检查参数组合是否合理
cssd-buffer simulate --days 30 --arrival-rate 5 --service-rate 2 --servers 3
```

---

### Q3: 仿真结果不稳定，每次运行结果差异大

**现象**：连续两次运行相同参数，输出结果差异超过 10%

**原因**：仿真随机种子未固定，或重仿真次数太少

**排查步骤**：
1. 检查是否使用了 `--seed` 参数
2. 置信区间宽度是否过大

**解决方案**：
```bash
# 使用固定随机种子（结果可复现）
cssd-buffer simulate --days 30 --arrival-rate 20 --servers 3 --seed 42

# 增加重仿真次数以收窄置信区间
# （在代码中修改 run_replications 的 n_replications 参数）
```

**注意**：即使固定种子，由于预热期检测算法的随机性，多次运行间会有小幅波动，这是正常现象。

---

### Q4: 延误概率非常高（> 50%）

**现象**：
```
延误概率: 67.5%
```

**含义**：约 2/3 的手术需要等待消毒服务

**排查步骤**：
1. 利用率是否过高（> 85%）？
2. 服务时间设置是否合理？
3. 消毒锅数量是否与手术室规模匹配？

**解决方案**：
```bash
# 查找最优消毒锅数量（利用率维持在 70%-85%）
cssd-buffer scenario --scenarios-file data/sample_scenarios.csv

# 或手动调整参数测试
cssd-buffer simulate --arrival-rate 20 --service-rate 2 --servers 4
```

---

## 数据导入类

### Q5: CSV 文件格式错误

**现象**：
```
Error: 无法解析 data/sample_surgery_daily.csv
```

**排查步骤**：
1. 检查 CSV 文件是否存在
2. 检查文件编码（应使用 UTF-8）
3. 检查列标题是否正确

**正确格式示例**：

`data/sample_surgery_daily.csv`:
```csv
date,surgeries
2024-01-01,45
2024-01-02,52
```

`data/sample_cssd_config.csv`:
```csv
parameter,value
sterilizer_count,3
service_time_avg,30
service_time_std,5
```

**解决方案**：
```bash
# 使用示例数据先验证流程
cssd-buffer import-data \
  --surgery-file data/sample_surgery_daily.csv \
  --cssd-file data/sample_cssd_config.csv
```

---

### Q6: 导入数据后 `recommend` 命令无输出

**现象**：
```bash
$ cssd-buffer import-data --surgery-file data/sample_surgery_daily.csv
数据导入成功

$ cssd-buffer recommend
(无输出)
```

**原因**：导入的数据可能未正确保存，或 `recommend` 命令需要特定数据格式

**排查步骤**：
1. 检查 `--verbose` 是否显示更多信息
2. 确认导入命令执行成功
3. 检查 `data/` 目录下是否生成了缓存文件

**替代方案**：
```bash
# 直接使用命令行参数运行仿真
cssd-buffer simulate --days 30 --arrival-rate 20 --service-rate 2 --servers 3

# 然后生成报告
cssd-buffer report --format table
```

---

## 性能与稳定性类

### Q7: 大规模仿真运行时间过长

**现象**：
```
运行 1000 天仿真，耗时超过 60 秒
```

**排查步骤**：
1. 减少仿真天数
2. 减少重仿真次数
3. 检查是否有多余的日志输出

**解决方案**：
```bash
# 先用小规模测试参数
cssd-buffer simulate --days 30 --arrival-rate 20 --servers 3

# 再大规模运行
cssd-buffer simulate --days 1000 --arrival-rate 20 --servers 3 --output-file result.json
```

**性能参考**：
- 30 天仿真：< 1 秒
- 100 天仿真：< 5 秒
- 1000 天仿真：< 30 秒

---

### Q8: 内存占用过高

**现象**：运行仿真时内存占用超过 500MB

**解决方案**：
```bash
# 减少仿真天数
cssd-buffer simulate --days 100 --arrival-rate 50 --servers 5

# 或查看当前环境的内存限制
```

---

## 配置与参数类

### Q9: YAML 配置文件格式错误

**现象**：
```
Error: 无效的 YAML 格式
```

**排查步骤**：
1. 检查 YAML 语法（缩进使用空格，不能用 Tab）
2. 检查是否有多余的特殊字符
3. 参考 `config.yaml.example`

**正确格式示例**：

```yaml
# 消毒供应室配置
sterilizer_count: 3
service_time_avg: 30  # 分钟
service_time_std: 5   # 分钟

# 仿真参数
arrival_rate: 20      # 每日手术量
simulation_days: 30
```

---

### Q10: 预置模板（preset）无法加载

**现象**：
```
Error: 预置 'xxx' 不存在
```

**排查步骤**：
1. 确认预置名称拼写正确
2. 检查 `data/presets/` 目录下是否有对应文件

**可用预置**：
```bash
# 列出所有可用预置
ls data/presets/

# 使用正确的预置名称
cssd-buffer simulate --preset tier3 --days 30
```

---

### Q11: 参数超出合理范围

**现象**：
```
Error: 服务台数量c必须>=1
Error: 到达率λ必须>0
Error: 季节系数必须>0
```

**原因**：参数验证机制已启用，防止物理上不可能的配置

**解决方案**：
```bash
# 消毒锅数量至少为 1
cssd-buffer simulate --servers 1

# 到达率必须为正数
cssd-buffer simulate --arrival-rate 1

# 季节系数必须为正数
cssd-buffer simulate --arrival-rate 20 --service-rate 2
```

---

## 获取帮助

如果以上方法无法解决您的问题，请尝试：

```bash
# 查看完整帮助
cssd-buffer --help
cssd-buffer simulate --help
cssd-buffer report --help

# 使用 verbose 模式获取更多调试信息
cssd-buffer simulate --days 30 --verbose
```

---

## 报告问题

如果发现 bug，请检查：
1. 错误信息的完整内容
2. 使用的参数组合
3. 数据文件格式

并参考 GitHub 仓库的 issue 模板提交问题。