#!/bin/bash
# CSSD器械包缓冲库存计算器 - 演示脚本
# 使用方法: bash demo.sh
# 依赖: Python 3.8+, pip install -r requirements.txt

set -e

echo "=============================================="
echo "CSSD器械包缓冲库存计算器 - 完整演示流程"
echo "=============================================="
echo ""

# 确保在脚本所在目录
cd "$(dirname "$0")"

# 设置Python模块路径
export PYTHONPATH="${PWD}:${PYTHONPATH}"

# 安装依赖（如果尚未安装）
echo ">>> 检查依赖..."
pip install -q simpy click tabulate pytest pyyaml 2>/dev/null || true
echo ""

# ============ 步骤1: 导入示例数据 ============
echo "=============================================="
echo "步骤1: 导入历史手术量和CSSD配置数据"
echo "=============================================="
python -m src.cli --verbose import-data \
    --surgery-file data/sample_surgery_daily.csv \
    --cssd-file data/sample_cssd_config.csv
echo ""

# ============ 步骤2: 运行仿真 ============
echo "=============================================="
echo "步骤2: 运行M/M/c排队仿真"
echo "=============================================="
python -m src.cli simulate \
    --days 30 \
    --arrival-rate 0.0139 \
    --service-rate 0.0333 \
    --servers 3 \
    --seed 42
echo ""

# ============ 步骤3: 生成库存建议 ============
echo "=============================================="
echo "步骤3: 基于已导入数据生成库存建议"
echo "=============================================="
python -m src.cli recommend \
    --current-stock 50 \
    --month 4
echo ""

# ============ 步骤4: 生成完整报告（表格+可视化） ============
echo "=============================================="
echo "步骤4: 生成完整分析报告（含可视化）"
echo "=============================================="
python -m src.cli report \
    --format table \
    --visual
echo ""

# ============ 步骤5: 导出JSON结果 ============
echo "=============================================="
echo "步骤5: 导出仿真结果为JSON"
echo "=============================================="
python -m src.cli report \
    --format text \
    --export-json demo_output.json
echo ""
echo ">>> 已导出JSON到: demo_output.json"
echo ""

# ============ 步骤6: 多场景对比 ============
echo "=============================================="
echo "步骤6: 多场景对比分析"
echo "=============================================="
python -m src.cli scenario \
    --scenarios-file data/sample_scenarios.csv
echo ""

# ============ 步骤7: 使用预置配置 ============
echo "=============================================="
echo "步骤7: 使用预置配置快速运行（三甲医院场景）"
echo "=============================================="
python -m src.cli simulate \
    --preset tier3 \
    --days 14
echo ""

# ============ 清理临时文件 ============
echo "=============================================="
echo "清理临时文件..."
echo "=============================================="
rm -f demo_output.json
echo ">>> 已清理 demo_output.json"
echo ""

echo "=============================================="
echo "演示完成！"
echo "=============================================="
echo ""
echo "更多命令示例:"
echo "  cssd-buffer simulate --days 30 --arrival-rate 0.3 --service-rate 0.05 --servers 3"
echo "  cssd-buffer scenario --arrival-rates 0.2 0.3 0.4 --service-rate 0.05 --servers 2 3 4"
echo "  cssd-buffer interactive"
echo ""
echo "详细文档请查看 README.md"