# 🚀 快速集成指南 - SQLite 数据层

## 📋 5分钟快速开始

### 1. 安装依赖

```bash
cd /opt/family-a-share/daily_stock_analysis
pip install sqlalchemy
```

### 2. 初始化数据库

```python
# 在你的 main.py 或任何初始化脚本中：
from src.data_layer import init_database

# 创建数据库和所有表
repo = init_database("sqlite:///market.db")
print("✅ Database initialized")
```

### 3. 现有代码中的三处关键修改

#### 修改 1: main.py 中的日数据生成

**Before:**
```python
def generate_daily_report():
    daily_data = {}
    for stock_id in STOCK_IDS:
        ohlcv = fetch_from_api(stock_id)
        daily_data[stock_id] = ohlcv
    
    # 写入文件
    with open(f"reports/report_{date.today()}.md", "w") as f:
        f.write(format_report(daily_data))
```

**After:**
```python
from src.data_layer import DataRepository, IncrementalDataFetcher
from src.data_provider.akshare_fetcher import AkshareProvider

def generate_daily_report():
    repo = DataRepository("sqlite:///market.db")
    fetcher = IncrementalDataFetcher(repo, AkshareProvider())
    
    # 增量获取 + 自动保存到 SQLite
    for stock_id in STOCK_IDS:
        success = fetcher.fetch_daily_data(stock_id)
        if success:
            print(f"✅ {stock_id} data stored")
```

#### 修改 2: report_aggregator.py 中的周报生成

**Before:**
```python
def generate_weekly_report(self, year: int, week: int) -> str:
    # 加载所有日报 MD 文件
    daily_reports = self._load_daily_reports_for_week(year, week)
    
    # 重新计算聚合
    aggregated = self._aggregate_daily_data(daily_reports)
    
    # 生成报告（耗时 10-30s）
    return self._format_markdown(aggregated)
```

**After:**
```python
def generate_weekly_report(self, year: int, week: int) -> str:
    from src.data_layer import DataRepository
    from src.data_layer.models import WeeklyAggregate
    
    repo = DataRepository("sqlite:///market.db")
    session = repo.get_session()
    
    # 直接查询预计算表（<100ms）
    aggregates = session.query(WeeklyAggregate).filter(
        WeeklyAggregate.year == year,
        WeeklyAggregate.week == week
    ).all()
    session.close()
    
    # 格式化报告
    return self._format_markdown_from_aggregates(aggregates)
```

**同样修改月报生成**:
```python
def generate_monthly_report(self, year: int, month: int) -> str:
    from src.data_layer import DataRepository
    from src.data_layer.models import MonthlyAggregate
    
    repo = DataRepository("sqlite:///market.db")
    session = repo.get_session()
    
    aggregates = session.query(MonthlyAggregate).filter(
        MonthlyAggregate.year == year,
        MonthlyAggregate.month == month
    ).all()
    session.close()
    
    return self._format_markdown_from_aggregates(aggregates)
```

#### 修改 3: 周末/月末更新聚合表

**在日报生成后调用**：

```python
from datetime import date
from src.data_layer import IncrementalDataFetcher

def run_daily_pipeline():
    # ... 现有的日数据生成代码 ...
    
    # 新增：周五更新周报数据
    if date.today().weekday() == 4:  # 周五
        year, week, _ = date.today().isocalendar()
        for stock_id in STOCK_IDS:
            fetcher.compute_aggregates(
                stock_id,
                year=year,
                week=week
            )
        print(f"✅ Weekly aggregates updated for W{week}")
    
    # 新增：月初更新上月月报数据
    if date.today().day == 1:  # 月初
        last_month = date.today().replace(day=1) - timedelta(days=1)
        for stock_id in STOCK_IDS:
            fetcher.compute_aggregates(
                stock_id,
                year=last_month.year,
                month=last_month.month
            )
        print(f"✅ Monthly aggregates updated for {last_month.year}-{last_month.month}")
```

---

## 📁 文件结构

```
daily_stock_analysis/
├── src/
│   ├── data_layer/              # 🆕 新数据层模块
│   │   ├── __init__.py
│   │   ├── models.py            # ORM 模型（DailyOHLCV, WeeklyAggregate 等）
│   │   ├── repository.py        # 数据访问层（CRUD + 聚合）
│   │   ├── incremental_fetcher.py  # 增量获取引擎
│   │   ├── migrations.py        # 数据库初始化
│   │   └── integration_example.py  # 完整示例
│   ├── services/
│   │   └── report_aggregator.py # ✏️ 修改此处（查询方式改为 SQL）
│   └── ...
├── main.py                      # ✏️ 修改此处（使用新数据层）
├── market.db                    # 🆕 SQLite 数据库文件（自动创建）
├── DATA_LAYER_DESIGN.md         # 📚 完整设计文档
├── GITHUB_RESEARCH_SYNTHESIS.md # 📚 研究综合
└── ...
```

---

## 🧪 验证集成是否成功

### 测试 1: 数据库初始化

```python
from src.data_layer import init_database

repo = init_database("sqlite:///market.db")
print("✅ Database initialized")

# 检查表是否存在
session = repo.get_session()
result = session.execute("SELECT name FROM sqlite_master WHERE type='table'")
tables = [row[0] for row in result]
session.close()

print(f"Tables created: {tables}")
# 应输出: daily_ohlcv, technical_indicators, weekly_aggregate, ...
```

### 测试 2: 增量数据获取

```python
from datetime import date
from src.data_layer import DataRepository, IncrementalDataFetcher
from src.data_provider.akshare_fetcher import AkshareProvider

repo = DataRepository("sqlite:///market.db")
fetcher = IncrementalDataFetcher(repo, AkshareProvider())

# 获取单只股票数据
result = fetcher.fetch_daily_data("000001")
print(f"Fetch result: {result}")

# 检查数据是否插入
session = repo.get_session()
count = session.query(repo.get_session().execute(
    "SELECT COUNT(*) FROM daily_ohlcv"
)).scalar()
session.close()

print(f"Records in database: {count}")
```

### 测试 3: 聚合表查询

```python
from src.data_layer import DataRepository
from src.data_layer.models import WeeklyAggregate
from datetime import date

repo = DataRepository("sqlite:///market.db")
session = repo.get_session()

# 查询最新周聚合
year, week, _ = date.today().isocalendar()
agg = session.query(WeeklyAggregate).filter(
    WeeklyAggregate.year == year,
    WeeklyAggregate.week == week
).first()

session.close()

if agg:
    print(f"✅ Found aggregate: {agg.stock_id} {year}-W{week}")
else:
    print("ℹ️  No aggregates yet (run after Friday/month-end)")
```

---

## 🔧 常见问题

### Q1: 如何从旧的 Markdown 报告迁移数据？

```python
# 迁移脚本
from pathlib import Path
from src.data_layer import DataRepository
import re
from datetime import date

repo = DataRepository("sqlite:///market.db")

# 扫描 reports/ 目录中的所有 Markdown 文件
for md_file in Path("reports").glob("report_*.md"):
    # 从文件名提取日期
    match = re.match(r"report_(\d{4})(\d{2})(\d{2})", md_file.name)
    if not match:
        continue
    
    report_date = date(int(match.group(1)), int(match.group(2)), int(match.group(3)))
    
    # 解析 Markdown 获取数据
    with open(md_file, "r") as f:
        content = f.read()
    
    # 提取股票数据（使用你现有的解析逻辑）
    daily_data = parse_markdown_report(content)
    
    # 插入到 SQLite
    for stock_data in daily_data:
        repo.insert_daily_ohlcv(
            stock_id=stock_data["stock_id"],
            stock_name=stock_data["stock_name"],
            date_=report_date,
            ohlcv={
                "open": stock_data["open"],
                "high": stock_data["high"],
                "low": stock_data["low"],
                "close": stock_data["close"],
                "volume": stock_data["volume"]
            }
        )

print("✅ Migration complete")
```

### Q2: 如何查看数据库内容？

```bash
# 安装 sqlite3 命令行工具
sudo apt-get install sqlite3

# 打开数据库
sqlite3 market.db

# 查看表
sqlite> .tables
sqlite> SELECT COUNT(*) FROM daily_ohlcv;
sqlite> SELECT * FROM daily_ohlcv LIMIT 10;
```

### Q3: 如何重置数据库？

```python
# 删除所有数据（保留表结构）
from src.data_layer import DataRepository

repo = DataRepository("sqlite:///market.db")
session = repo.get_session()
session.execute("DELETE FROM daily_ohlcv")
session.execute("DELETE FROM technical_indicators")
session.execute("DELETE FROM weekly_aggregate")
session.execute("DELETE FROM monthly_aggregate")
session.commit()
session.close()

print("✅ Database cleared")
```

或者直接删除数据库文件：
```bash
rm market.db
# 下次运行时会自动重建
```

---

## 📊 性能检查清单

运行以下检查来验证性能改进：

```python
import time
from datetime import date
from src.data_layer import DataRepository
from src.data_layer.models import WeeklyAggregate

repo = DataRepository("sqlite:///market.db")

# 1. 检查查询速度
start = time.time()
session = repo.get_session()
year, week, _ = date.today().isocalendar()
result = session.query(WeeklyAggregate).filter(
    WeeklyAggregate.year == year,
    WeeklyAggregate.week == week
).all()
session.close()
elapsed = time.time() - start

print(f"✅ Query time: {elapsed*1000:.1f}ms (target: <100ms)")
print(f"✅ Records returned: {len(result)}")

# 2. 检查存储大小
import os
db_size = os.path.getsize("market.db") / (1024*1024)  # MB
print(f"✅ Database size: {db_size:.1f}MB (target: <50MB/year)")

# 3. 检查增量获取
last_date = repo.get_last_fetch_date("000001")
print(f"✅ Last fetch date: {last_date}")
print(f"✅ Next fetch will only get: {date.today() - last_date} days of new data")
```

---

## 🎯 验收标准

集成完成后，应满足以下条件：

- [ ] 数据库初始化成功（`market.db` 文件存在）
- [ ] 日数据成功插入 SQLite（无文件写入）
- [ ] 周报/月报从 SQLite 查询（<1 秒生成）
- [ ] 存储大小 <50MB/year（vs 旧方案 500MB）
- [ ] 邮件发送功能仍正常（从 P1 继承）
- [ ] GitHub Actions 自动运行（如已配置）

---

## 📞 下一步行动

1. **立即**：安装 sqlalchemy，运行初始化测试
2. **今天**：修改 main.py 使用新数据层
3. **明天**：修改 report_aggregator.py 查询方式
4. **周末**：运行周报生成验证聚合表
5. **下周**：设置 GitHub Actions 自动化

---

## 📚 相关文档

- `DATA_LAYER_DESIGN.md` - 完整架构设计（2000+ 行）
- `GITHUB_RESEARCH_SYNTHESIS.md` - GitHub 最佳实践参考
- `src/data_layer/integration_example.py` - 完整示例代码

---

**状态**: ✅ 已完成设计 | 🚀 准备集成 | 🧪 需测试验证

