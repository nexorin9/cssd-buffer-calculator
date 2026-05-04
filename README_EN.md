# CSSD Instrument Pack Buffer Inventory Calculator

A queueing theory M/M/c model simulator for surgical arrival rates and sterilization service rates, helping Central Sterile Supply Department (CSSD) calculate safe buffer inventory.

## Features

This tool provides the following features:

### Core Simulation
- **M/M/c Queue Simulation**: Multi-server queue model based on Poisson arrivals and exponential service
- **Buffer Inventory Calculation**: Recommended buffer inventory based on 95th percentile queue length
- **Steady-State Detection**: Automatic detection of warmup and steady-state periods, excluding initial unstable data
- **Confidence Intervals**: Supports multiple re-simulations and Bootstrap method for result confidence intervals

### Analysis & Optimization
- **Multi-Scenario Comparison**: Run multiple parameter simulations in parallel to compare different configurations
- **Optimal Server Analysis**: Automatically find optimal number of sterilizers in the 70%-85% utilization range
- **Break-Even Analysis**: Calculate critical arrival rate when system reaches 100% utilization
- **Seasonal Adjustment**: Adjust inventory recommendations based on monthly surgery volume fluctuation coefficients

### Visualization & Reporting
- **ASCII Visualization**: Terminal-friendly queue timeline, utilization bars, inventory comparison charts, seasonal coefficient radar charts
- **Risk Alerts**: Three-level warnings for utilization overload, delay probability, and emergency thresholds
- **Multi-Format Export**: Support for JSON, CSV, and text report export

### Configuration & Data
- **YAML Configuration Management**: Configurable simulation parameters and threshold settings
- **CSV Data Import**: Support for importing historical surgery volume and CSSD configuration
- **Preset Templates**: Various configuration templates for tier-3 hospitals, community hospitals, and specialized hospitals

### CLI Commands

| Command | Description |
|---------|-------------|
| `simulate` | Run M/M/c queue simulation |
| `import-data` | Import historical surgery volume and CSSD configuration |
| `recommend` | Generate inventory recommendations based on imported data |
| `report` | Generate complete analysis report (with visualization) |
| `interactive` | Interactive parameter input mode |
| `scenario` | Multi-scenario comparison analysis |

Global options: `--verbose/-v` (detailed logs), `--output-file/-o` (output to file)

## Installation

```bash
pip install -r requirements.txt
```

## Quick Demo

Run the complete demo flow (import data → simulate → generate report → export):

```bash
bash demo.sh
```

Demo contents:
1. Import historical surgery volume and CSSD configuration data
2. Run M/M/c queue simulation
3. Generate inventory recommendations based on data
4. Generate complete analysis report (with ASCII visualization)
5. Export simulation results as JSON
6. Multi-scenario comparison analysis
7. Quick run using preset configurations

## Usage Examples

### Scenario 1: Quick Simulation (Direct Parameter Specification)

Run simulation directly with CLI parameters without importing historical data:

```bash
cssd-buffer simulate --days 30 --arrival-rate 0.3 --service-rate 0.05 --servers 3
```

Parameter description:
- `--days`: Simulation days, recommend at least 14 days
- `--arrival-rate`: Arrival rate λ (number of instrument packs arriving per minute)
- `--service-rate`: Service rate μ (number of instrument packs completed per minute)
- `--servers`: Number of sterilizers (number of servers c)

### Scenario 2: Simulation After Importing Historical Data

Import historical surgery volume and CSSD configuration from CSV files, then run simulation:

```bash
# Import data
cssd-buffer import-data \
  --surgery-file data/sample_surgery_daily.csv \
  --cssd-file data/sample_cssd_config.csv

# Run simulation based on imported data
cssd-buffer simulate

# Generate inventory recommendations
cssd-buffer recommend --current-stock 50 --month 4
```

### Scenario 3: Generate Complete Report (With Visualization)

```bash
# Generate text report
cssd-buffer report --format text

# Generate table report
cssd-buffer report --format table

# Generate report with visualization
cssd-buffer report --format table --visual
```

### Scenario 4: Multi-Scenario Comparison

```bash
# Define multi-scenario via CSV file
cssd-buffer scenario --scenarios-file data/sample_scenarios.csv

# CLI parameter combination comparison
cssd-buffer scenario \
  --arrival-rates 0.2 0.3 0.4 \
  --service-rate 0.05 \
  --servers 2 3 4 5
```

### Scenario 5: Optimization Analysis

```bash
# Find optimal sterilizer configuration (utilization 70%-85%)
cssd-buffer scenario \
  --arrival-rate 0.3 \
  --service-rate 0.05 \
  --find-optimal

# Find break-even point
cssd-buffer scenario \
  --arrival-rates 0.1 0.2 0.3 \
  --service-rate 0.05 \
  --servers 3 \
  --find-breakeven
```

### Scenario 6: Using Preset Configurations

```bash
# Tier-3 hospital configuration (5 sterilizers, high surgery volume)
cssd-buffer simulate --preset tier3 --days 30

# Community hospital configuration (2 sterilizers, low surgery volume)
cssd-buffer simulate --preset community --days 30

# Specialized hospital configuration (3 sterilizers, high seasonal variation)
cssd-buffer simulate --preset specialized --days 30
```

### Scenario 7: Interactive Input

```bash
cssd-buffer interactive
```

Interactively input parameters (simulation days, daily surgery volume, number of sterilizers, service time, current stock, target month).

### Scenario 8: Result Export

```bash
# Export in JSON format
cssd-buffer report --export-json result.json

# Export in CSV format
cssd-buffer report --export-csv result.csv

# Export complete text report
cssd-buffer report --output-file report.txt
```

### Scenario 9: Verbose Logging Mode

```bash
cssd-buffer simulate --days 30 --arrival-rate 0.3 --service-rate 0.05 --servers 3 --verbose
```

The `--verbose` option outputs detailed logs of the simulation process, helping understand simulation logic and troubleshoot issues.

## Output Interpretation

### Core Metrics Description

| Metric | Meaning | Assessment Criteria |
|--------|---------|---------------------|
| **Utilization (ρ)** | Sterilizer actual service time/total time, reflecting equipment busyness | ρ<70%: Idle; 70%-85%: Normal; 85%-100%: Tight; ρ≥100%: Overloaded |
| **Delay Probability** | Probability of surgery waiting for sterilization exceeding threshold (default 10 minutes) | <5%: Good; 5%-15%: Attention; >15%: Warning |
| **Recommended Buffer Inventory** | Calculated based on 95th percentile queue length, ensuring inventory is sufficient in 95% of cases | Should be adjusted with seasonal coefficient |
| **Seasonal Coefficient** | Monthly surgery volume fluctuation ratio relative to annual average | >1.0: Peak season; <1.0: Off season |

### Risk Levels

Simulation results output risk level assessments:

| Risk Level | Color | Meaning |
|------------|-------|---------|
| Safe | Green | System running stably, inventory sufficient |
| Attention | Yellow | Utilization is high, recommend attention |
| Danger | Red | System approaching overload, requires immediate action |

### Emergency Thresholds

Results include three-level alert lines:

- **Low Alert Line**: Enter attention state when inventory falls below this value
- **Medium Alert Line**: Enter warning state when inventory falls below this value
- **High Alert Line**: Enter emergency state when inventory falls below this value

### How to Interpret Simulation Results

1. **Utilization ρ is the key metric**: If ρ ≥ 85%, it indicates sterilization service capacity is tight and needs more sterilizers or process optimization
2. **Delay probability reflects service quality**: Excessive delay probability means longer surgery waiting times, affecting surgery scheduling
3. **Recommended buffer inventory should consider seasonal factors**: Peak seasons (such as spring and autumn surgery peaks) require higher buffer inventory
4. **Multiple simulation results may vary slightly**: Due to simulation randomness, each run may have slight fluctuations, which is normal

## Configuration File Format

This tool uses YAML format configuration files. Copy `config.yaml.example` to `config.yaml` and modify parameters accordingly.

### Complete Configuration Example

```yaml
cssd:
  # Number of sterilizers
  sterilizer_count: 3
  # Average service time (minutes/batch)
  service_time_avg: 30.0
  # Service time standard deviation (minutes)
  service_time_std: 5.0

simulation:
  # Arrival rate λ (number of surgical instrument packs arriving per minute)
  arrival_rate_lambda: 0.5
  # Service rate μ (number of instrument packs serviced per minute)
  service_rate_mu: 2.0
  # Simulation duration (days)
  simulation_duration_days: 30
  # Warmup period (days), used to exclude initial unstable state
  warmup_days: 5
  # Random seed (for result reproducibility)
  random_seed: 42

buffer:
  # Percentile for recommended inventory
  percentile: 0.95
  # Safety factor (recommended inventory = percentile × safety factor)
  safety_factor: 1.2

thresholds:
  # Delay threshold (minutes), exceeding this time is considered a delay
  delay_threshold_minutes: 10
  # Utilization warning threshold
  utilization_warning: 0.7
  # Utilization danger threshold
  utilization_danger: 0.85
```

### Configuration Items

#### cssd Section
| Config Item | Type | Description |
|-------------|------|-------------|
| `sterilizer_count` | int | Number of sterilizers, must be >= 1 |
| `service_time_avg` | float | Average service time (minutes/batch) |
| `service_time_std` | float | Service time standard deviation (minutes) |

#### simulation Section
| Config Item | Type | Description |
|-------------|------|-------------|
| `arrival_rate_lambda` | float | Arrival rate λ, number of instrument packs arriving per minute, must be > 0 |
| `service_rate_mu` | float | Service rate μ, number of instrument packs serviced per minute, must be > 0 |
| `simulation_duration_days` | int | Simulation days, recommend at least 14 days |
| `warmup_days` | int | Warmup period days, excludes initial unstable state |
| `random_seed` | int | Random seed, for result reproducibility |

#### buffer Section
| Config Item | Type | Description |
|-------------|------|-------------|
| `percentile` | float | Percentile for recommended inventory, default 0.95 means 95% confidence |
| `safety_factor` | float | Safety factor, default 1.2 |

#### thresholds Section
| Config Item | Type | Description |
|-------------|------|-------------|
| `delay_threshold_minutes` | float | Delay threshold (minutes) |
| `utilization_warning` | float | Utilization warning threshold, default 0.7 |
| `utilization_danger` | float | Utilization danger threshold, default 0.85 |

### CSV Data Format

#### Historical Surgery Volume CSV

CSV file must contain `date` (date) and `count` or `surgery_count` (surgery count) columns:

```csv
date,count
2024-01-01,18
2024-01-02,22
2024-01-03,15
...
```

Also supports Chinese column names `日期` and `手术量`.

#### CSSD Configuration CSV

CSV file must contain `sterilizer_count` (number of sterilizers) and `service_time_avg` (average service time) columns:

```csv
sterilizer_count,service_time_avg
3,30.0
```

Also supports Chinese column names `消毒锅数量` and `平均服务时间`.

## Directory Structure

```
cssd-buffer-calculator/
├── src/                    # Source code
│   ├── models.py           # Data models
│   ├── data_loader.py      # Data import
│   ├── simulator.py        # Queueing theory simulation engine
│   ├── buffer_calculator.py # Buffer inventory calculation
│   ├── report_generator.py # Report generation
│   ├── visualizer.py       # ASCII visualization
│   ├── cli.py              # CLI entry point
│   └── ...
├── data/                   # Sample data
│   ├── sample_surgery_daily.csv
│   └── sample_cssd_config.csv
├── tests/                  # Unit tests
├── docs/                   # Documentation
├── requirements.txt
└── README.md
```

## Applicable Scenarios

- CSSD head nurses calculating safe inventory
- Operating room managers evaluating sterilization service capacity
- Hospital operations analysts doing resource planning
