# Kronos集成 - 快速开始（5分钟部署）

## 步骤1：安装依赖（1分钟）

```bash
cd /opt/family-a-share/Kronos
pip install -r requirements.txt

cd /opt/family-a-share/daily_stock_analysis
pip install matplotlib pandas sqlalchemy
```

## 步骤2：创建数据表（30秒）

```bash
cd /opt/family-a-share/daily_stock_analysis

python3 -c "
from sqlalchemy import create_engine
from src.data_layer.kronos_models import Base
engine = create_engine('sqlite:///data/stock_analysis.db')
Base.metadata.create_all(engine)
print('✅ kronos_predictions表已创建')
"
```

## 步骤3：测试预测（2分钟）

```bash
# 运行预测（4只股票，约2分钟）
python3 run_daily_kronos.py

# 验证数据
python3 -c "
import sqlite3
conn = sqlite3.connect('data/stock_analysis.db')
cursor = conn.cursor()
cursor.execute('SELECT COUNT(*) FROM kronos_predictions')
count = cursor.fetchone()[0]
print(f'✅ 已保存 {count} 条预测记录')
conn.close()
"
```

## 步骤4：生成图表（30秒）

```bash
# 生成PNG图表
python3 generate_kronos_charts.py

# 查看结果
ls -lh data/cache/kronos_charts/*.png
```

## 步骤5：验证周报（1分钟）

```bash
# 生成本周周报（含Kronos图表）
python3 -c "
from datetime import date
from src.services.enhanced_report_aggregator import generate_weekly_report_with_kronos

today = date.today()
year, week, _ = today.isocalendar()

report_path = generate_weekly_report_with_kronos(
    db_path='data/stock_analysis.db',
    year=year,
    week=week,
    stock_codes=['000009', '000049', '002340', '600703']
)
print(f'✅ 周报已生成: {report_path}')
"

# 查看周报
cat reports/weekly/weekly_report_*.md
```

## 完成！

如果所有步骤成功，你已完成Kronos集成。

**下一步**：编辑 `.github/workflows/00-daily-analysis.yml` 添加Kronos步骤（详见 KRONOS_INTEGRATION.md）

---

## 故障排查

### 错误："No module named 'model'"
```bash
cd /opt/family-a-share/Kronos
pip install torch transformers
```

### 错误："no such table: kronos_predictions"
重新运行步骤2创建表

### 预测耗时超过5分钟
```bash
# 减少采样次数（100 → 50）
python3 run_daily_kronos.py --sample-count 50
```
