# Kronos模型集成方案 - 完整部署文档

## 📋 方案概述

**核心理念**：每日运行Kronos预测并保存数据，仅在生成周报/月报时按需生成PNG图表。

```
每日流程（18:00 GitHub Actions）
├─ 获取4只股票OHLCV数据 → stock_daily表
├─ 运行Kronos预测（lookback=400, horizon=30）
├─ 保存预测JSON数据 → kronos_predictions表
└─ 生成日报（无Kronos图表）

周报流程（每周一）
├─ 读取kronos_predictions表最新数据
├─ 按需生成4张PNG图表
└─ 在周报Markdown中嵌入图表

月报流程（每月1日）
├─ 读取kronos_predictions表最新数据
├─ 按需生成4张PNG图表
└─ 在月报Markdown中嵌入图表
```

---

## 🗂️ 文件结构

```
daily_stock_analysis/
├─ src/
│  ├─ data_layer/
│  │  ├─ models.py                    # 现有数据模型
│  │  └─ kronos_models.py             # 🆕 Kronos预测数据表
│  └─ services/
│     ├─ kronos_runner.py             # 🆕 Kronos运行器（每日预测+保存）
│     ├─ kronos_chart_generator.py    # 🆕 图表生成器（周报/月报用）
│     └─ enhanced_report_aggregator.py # 🆕 增强版报告聚合器
├─ run_daily_kronos.py                # 🆕 每日Kronos预测脚本
├─ generate_kronos_charts.py          # 🆕 图表生成脚本（周报/月报调用）
└─ data/
   ├─ stock_analysis.db               # 现有数据库
   └─ cache/
      └─ kronos_charts/               # 🆕 PNG图表缓存目录
```

---

## 📊 数据库Schema

### 新增表：`kronos_predictions`

```sql
CREATE TABLE kronos_predictions (
    id INTEGER PRIMARY KEY,
    stock_code VARCHAR(10) NOT NULL,
    stock_name VARCHAR(50),
    
    -- 预测基准信息
    prediction_date DATE NOT NULL,      -- 预测生成日期
    origin_date DATE NOT NULL,          -- 原始数据最后日期
    origin_close FLOAT NOT NULL,        -- 原始收盘价
    
    -- 模型配置
    model_name VARCHAR(50) DEFAULT 'Kronos-base',
    lookback_bars INTEGER DEFAULT 400,
    pred_horizon_bars INTEGER DEFAULT 30,
    sample_count INTEGER DEFAULT 100,
    
    -- 预测数据（JSON格式）
    prediction_data TEXT NOT NULL,      -- {"dates": [...], "open": [...], "close": [...], ...}
    
    -- 统计摘要
    pred_close_mean FLOAT,
    pred_close_max FLOAT,
    pred_close_min FLOAT,
    pred_trend VARCHAR(20),             -- "上涨"/"下跌"/"震荡"
    
    -- 元数据
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    execution_time_seconds FLOAT,
    
    UNIQUE(stock_code, prediction_date)
);

CREATE INDEX ix_kronos_stock_pred_date ON kronos_predictions(stock_code, prediction_date);
CREATE INDEX ix_kronos_pred_date ON kronos_predictions(prediction_date);
```

---

## 🚀 部署步骤

### 阶段1：本地测试（必须完成）

#### 1.1 安装Kronos依赖

```bash
cd /opt/family-a-share/Kronos
pip install -r requirements.txt

# 验证Kronos可导入
python3 -c "from model import Kronos, KronosTokenizer, KronosPredictor; print('✅ Kronos OK')"
```

#### 1.2 创建数据库表

```bash
cd /opt/family-a-share/daily_stock_analysis

# 创建kronos_predictions表
python3 -c "
from sqlalchemy import create_engine
from src.data_layer.kronos_models import Base
engine = create_engine('sqlite:///data/stock_analysis.db')
Base.metadata.create_all(engine)
print('✅ Table created')
"
```

#### 1.3 测试单只股票预测（Dry Run）

```bash
# 仅运行预测，不保存数据库
python3 run_daily_kronos.py --dry-run --stocks 000009

# 预期输出：
# ✅ Prediction completed in XX.XXs
# Trend: 震荡, Change: +X.XX%
```

#### 1.4 测试完整流程（保存数据库）

```bash
# 运行4只股票的预测并保存
python3 run_daily_kronos.py

# 验证数据已保存
python3 -c "
import sqlite3
conn = sqlite3.connect('data/stock_analysis.db')
cursor = conn.cursor()
cursor.execute('SELECT stock_code, prediction_date, pred_trend FROM kronos_predictions ORDER BY prediction_date DESC LIMIT 4')
for row in cursor.fetchall():
    print(row)
conn.close()
"
```

#### 1.5 测试图表生成

```bash
# 生成PNG图表
python3 generate_kronos_charts.py

# 验证图表文件
ls -lh data/cache/kronos_charts/

# 预期输出：
# 000009_2026-12-01_kronos_prediction.png
# 000049_2026-12-01_kronos_prediction.png
# 002340_2026-12-01_kronos_prediction.png
# 600703_2026-12-01_kronos_prediction.png
```

---

### 阶段2：集成到GitHub Actions

#### 2.1 修改每日分析工作流

编辑 `.github/workflows/00-daily-analysis.yml`，在"执行股票分析"步骤**之后**添加：

```yaml
      - name: 运行Kronos预测
        run: |
          cd /opt/family-a-share/Kronos
          pip install -r requirements.txt
          cd /opt/family-a-share/daily_stock_analysis
          python3 run_daily_kronos.py --device cpu
        continue-on-error: true  # Kronos失败不阻断日报生成
```

#### 2.2 修改周报工作流

编辑 `.github/workflows/01-weekly-report.yml`，替换原有的"生成上一周的周报"步骤：

```yaml
      - name: 生成上一周的周报（自动触发）
        if: github.event_name == 'schedule'
        run: |
          # 先生成Kronos图表
          python3 generate_kronos_charts.py
          
          # 再生成周报（使用增强版聚合器）
          python3 -c "
from datetime import date
from src.services.enhanced_report_aggregator import generate_weekly_report_with_kronos

today = date.today()
year, week, _ = today.isocalendar()
prev_week = week - 1 if week > 1 else 52

generate_weekly_report_with_kronos(
    db_path='data/stock_analysis.db',
    year=year if prev_week != 52 else year - 1,
    week=prev_week,
    stock_codes=['000009', '000049', '002340', '600703']
)
          "
```

#### 2.3 修改月报工作流

编辑 `.github/workflows/02-monthly-report.yml`，替换原有的"生成上一个月的月报"步骤：

```yaml
      - name: 生成上一个月的月报（自动触发）
        if: github.event_name == 'schedule'
        run: |
          # 先生成Kronos图表
          python3 generate_kronos_charts.py
          
          # 再生成月报（使用增强版聚合器）
          python3 -c "
from datetime import date
from src.services.enhanced_report_aggregator import generate_monthly_report_with_kronos

today = date.today()
prev_month = today.month - 1 if today.month > 1 else 12
year = today.year if prev_month != 12 else today.year - 1

generate_monthly_report_with_kronos(
    db_path='data/stock_analysis.db',
    year=year,
    month=prev_month,
    stock_codes=['000009', '000049', '002340', '600703']
)
          "
```

---

### 阶段3：本地验证完整周报生成

```bash
cd /opt/family-a-share/daily_stock_analysis

# 1. 确保已有Kronos预测数据
python3 run_daily_kronos.py

# 2. 生成本周周报（含图表）
python3 -c "
from datetime import date
from src.services.enhanced_report_aggregator import generate_weekly_report_with_kronos

today = date.today()
year, week, _ = today.isocalendar()

generate_weekly_report_with_kronos(
    db_path='data/stock_analysis.db',
    year=year,
    week=week,
    stock_codes=['000009', '000049', '002340', '600703']
)
"

# 3. 检查生成的周报
cat reports/weekly/weekly_report_$(date +%Y)_W$(date +%V).md

# 预期包含：
# - Kronos预测数据（趋势、收盘价范围）
# - 嵌入的PNG图表引用：![xxx](../data/cache/kronos_charts/xxx.png)
```

---

## 📝 使用说明

### 手动运行每日预测

```bash
# 完整预测
python3 run_daily_kronos.py

# 指定日期
python3 run_daily_kronos.py --date 2026-12-01

# 仅测试（不保存）
python3 run_daily_kronos.py --dry-run

# 自定义参数
python3 run_daily_kronos.py --lookback 500 --horizon 60 --sample-count 200
```

### 手动生成图表

```bash
# 生成所有4只股票的图表
python3 generate_kronos_charts.py

# 仅生成特定股票
python3 generate_kronos_charts.py --stocks 000009,600703

# 自定义输出目录
python3 generate_kronos_charts.py --output-dir reports/images
```

### 查询预测数据

```bash
# 查看最新预测
python3 -c "
import sqlite3, json
conn = sqlite3.connect('data/stock_analysis.db')
cursor = conn.cursor()
cursor.execute('SELECT stock_code, stock_name, prediction_date, origin_close, pred_trend, pred_close_min, pred_close_max FROM kronos_predictions ORDER BY prediction_date DESC LIMIT 4')
for row in cursor.fetchall():
    print(f'{row[0]} ({row[1]}): {row[4]}, {row[3]:.2f} → {row[5]:.2f}~{row[6]:.2f}')
conn.close()
"
```

---

## 🔍 故障排查

### 问题1：Kronos模型加载失败

**症状**：`ModuleNotFoundError: No module named 'model'`

**解决**：
```bash
cd /opt/family-a-share/Kronos
pip install torch transformers
export PYTHONPATH="/opt/family-a-share/Kronos:$PYTHONPATH"
```

### 问题2：数据库表不存在

**症状**：`no such table: kronos_predictions`

**解决**：
```bash
python3 -c "
from sqlalchemy import create_engine
from src.data_layer.kronos_models import Base
engine = create_engine('sqlite:///data/stock_analysis.db')
Base.metadata.create_all(engine)
"
```

### 问题3：图表生成失败

**症状**：`No prediction found for xxx`

**解决**：先运行 `python3 run_daily_kronos.py` 确保有预测数据

### 问题4：GitHub Actions超时

**症状**：Kronos运行超过30分钟

**解决**：
- 减少 `--sample-count`（默认100 → 50）
- 增加 `timeout-minutes: 60` 在workflow中

---

## ✅ 验收清单

- [ ] 本地运行 `run_daily_kronos.py` 成功保存4只股票预测数据
- [ ] 数据库中存在 `kronos_predictions` 表，有4条记录
- [ ] 本地运行 `generate_kronos_charts.py` 生成4张PNG图表
- [ ] 图表文件存在于 `data/cache/kronos_charts/`
- [ ] 生成的周报包含Kronos预测数据和图表引用
- [ ] GitHub Actions每日分析工作流包含Kronos预测步骤
- [ ] GitHub Actions周报/月报工作流包含图表生成步骤

---

## 📊 预期数据流

```
Day 1 (18:00):
  stock_daily: [000009: 125 bars] → Kronos → kronos_predictions: [000009: 30-bar forecast JSON]
  
Day 2-7: 重复上述流程，每天更新 kronos_predictions

Week End (周一):
  kronos_predictions: 读取最新预测 → generate_charts → 4张PNG → 嵌入周报.md

Month End (每月1日):
  kronos_predictions: 读取最新预测 → generate_charts → 4张PNG → 嵌入月报.md
```

---

## 🎯 后续优化方向

1. **性能优化**：缓存Kronos模型，避免每次加载（节省5-10秒）
2. **GPU加速**：在有GPU的环境使用 `--device cuda`
3. **预测数据可视化**：在Web UI中展示Kronos预测曲线（读取JSON数据动态渲染）
4. **历史预测回测**：保留每日预测数据，对比实际走势评估模型准确度
5. **邮件附件**：将PNG图表作为邮件附件发送（修改 `EmailSender`）

---

## 📞 支持

遇到问题参考：
- Kronos官方文档：`/opt/family-a-share/Kronos/README.md`
- 数据层设计：`daily_stock_analysis/DATA_LAYER_DESIGN.md`
- 项目宪章：`/opt/family-a-share/AGENTS.md`
