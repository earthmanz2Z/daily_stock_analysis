# Kronos集成执行摘要

**执行日期**: 2026-12-04  
**状态**: ✅ 方案设计完成，待本地测试验证

---

## 🎯 核心设计

### 修正后的方案
- ✅ **每日运行Kronos预测** → 保存JSON数据到 `kronos_predictions` 表
- ✅ **PNG图表按需生成** → 仅在生成周报/月报时创建图表文件
- ✅ **数据与展示分离** → 数据落盘保证完整性，图表按需生成避免存储浪费

### 数据流
```
每日 18:00:
  获取OHLCV → Kronos预测 → 保存JSON → 生成日报（无图表）

每周一:
  读取预测JSON → 生成PNG图表 → 嵌入周报

每月1日:
  读取预测JSON → 生成PNG图表 → 嵌入月报
```

---

## 📂 交付文件清单

### 核心模块（5个新文件）
1. **`src/data_layer/kronos_models.py`** (205行)
   - `KronosPrediction` 数据模型
   - 存储预测JSON、统计摘要、模型配置

2. **`src/services/kronos_runner.py`** (328行)
   - `KronosRunner` 类：运行预测并保存数据
   - 方法：`fetch_historical_data`, `run_prediction`, `save_prediction`, `run_daily_predictions`

3. **`src/services/kronos_chart_generator.py`** (242行)
   - `KronosChartGenerator` 类：按需生成PNG图表
   - 方法：`fetch_latest_prediction`, `generate_chart`, `generate_charts_batch`

4. **`src/services/enhanced_report_aggregator.py`** (135行)
   - `generate_weekly_report_with_kronos()` - 包含Kronos图表的周报
   - `generate_monthly_report_with_kronos()` - 包含Kronos图表的月报

### 可执行脚本（2个）
5. **`run_daily_kronos.py`** (155行)
   - CLI: 每日运行Kronos预测
   - 参数: `--date`, `--dry-run`, `--lookback`, `--horizon`, `--device`

6. **`generate_kronos_charts.py`** (82行)
   - CLI: 批量生成图表（周报/月报使用）
   - 参数: `--stocks`, `--output-dir`

### 文档（2个）
7. **`KRONOS_INTEGRATION.md`** - 完整部署文档（400+行）
8. **`QUICK_START_KRONOS.md`** - 5分钟快速开始

---

## 🗄️ 数据库Schema

### 新增表: `kronos_predictions`
```sql
CREATE TABLE kronos_predictions (
    id INTEGER PRIMARY KEY,
    stock_code VARCHAR(10),
    prediction_date DATE,           -- 预测生成日期
    origin_date DATE,               -- 数据截止日期
    origin_close FLOAT,
    prediction_data TEXT,           -- JSON格式完整预测
    pred_close_mean/max/min FLOAT,  -- 统计摘要
    pred_trend VARCHAR(20),         -- 趋势判断
    model_name VARCHAR(50),
    lookback_bars INTEGER,
    pred_horizon_bars INTEGER,
    execution_time_seconds FLOAT,
    created_at DATETIME,
    UNIQUE(stock_code, prediction_date)
);
```

---

## ✅ 验证检查项

### 阶段1：本地功能测试
- [ ] 安装Kronos依赖成功
- [ ] 创建 `kronos_predictions` 表成功
- [ ] 单只股票预测 dry-run 成功
- [ ] 4只股票预测并保存数据库成功
- [ ] 数据库中有4条预测记录
- [ ] 生成4张PNG图表成功
- [ ] 图表文件存在于 `data/cache/kronos_charts/`

### 阶段2：周报集成测试
- [ ] 生成包含Kronos图表的周报成功
- [ ] 周报Markdown包含图表引用 `![xxx](../data/cache/...)`
- [ ] 图表相对路径正确，可在Markdown预览中显示

### 阶段3：GitHub Actions集成
- [ ] 修改 `00-daily-analysis.yml` 添加Kronos步骤
- [ ] 修改 `01-weekly-report.yml` 添加图表生成
- [ ] 修改 `02-monthly-report.yml` 添加图表生成
- [ ] GitHub Actions运行成功，无超时

---

## 🚀 部署步骤（快速版）

```bash
# 1. 安装依赖
cd /opt/family-a-share/Kronos && pip install -r requirements.txt
cd /opt/family-a-share/daily_stock_analysis && pip install matplotlib

# 2. 创建表
python3 -c "from sqlalchemy import create_engine; from src.data_layer.kronos_models import Base; Base.metadata.create_all(create_engine('sqlite:///data/stock_analysis.db'))"

# 3. 测试预测
python3 run_daily_kronos.py --dry-run

# 4. 正式运行
python3 run_daily_kronos.py

# 5. 生成图表
python3 generate_kronos_charts.py

# 6. 验证周报
python3 -c "from datetime import date; from src.services.enhanced_report_aggregator import generate_weekly_report_with_kronos; y,w,_=date.today().isocalendar(); generate_weekly_report_with_kronos('data/stock_analysis.db',y,w,['000009','000049','002340','600703'])"
```

---

## 📊 性能预估

### 每日Kronos预测
- **4只股票 × Kronos-base × 100采样**
- 预估耗时：**每只股票 60-90秒** → 总计 **4-6分钟**
- 数据大小：每条预测 ~10KB JSON → **40KB/天** → **1.2MB/月**

### 图表生成
- **4张PNG图表**
- 预估耗时：**每张5秒** → 总计 **20秒**
- 文件大小：每张 ~100KB → **400KB/周** → **1.6MB/月**

### GitHub Actions影响
- 每日分析：增加 **4-6分钟**（可接受，总耗时 <15分钟）
- 周报：增加 **20秒**（图表生成）
- 月报：增加 **20秒**（图表生成）

---

## 🎓 技术亮点

1. **数据与展示分离**：预测数据以JSON格式持久化，图表按需生成
2. **增量设计**：UNIQUE约束防止重复预测，支持幂等重试
3. **容错设计**：Kronos失败不阻断日报生成（`continue-on-error: true`）
4. **统计摘要**：预存 min/max/mean 避免每次解析完整JSON
5. **延迟加载**：Kronos模型仅在首次预测时加载，节省内存

---

## 📝 待办事项

### 立即行动（阻断）
- [ ] 本地运行完整测试（步骤1-6）
- [ ] 验证4只股票数据完整性
- [ ] 检查图表PNG质量

### 后续优化（非阻断）
- [ ] 添加Kronos模型缓存（减少加载时间）
- [ ] GPU支持（`--device cuda`）
- [ ] Web UI集成（前端展示Kronos预测曲线）
- [ ] 历史预测回测（评估模型准确度）

---

## 🔗 相关链接

- 完整文档：`daily_stock_analysis/KRONOS_INTEGRATION.md`
- 快速开始：`daily_stock_analysis/QUICK_START_KRONOS.md`
- Kronos官方：`/opt/family-a-share/Kronos/README.md`
- 项目宪章：`/opt/family-a-share/AGENTS.md`

---

## 📞 下一步行动

**由你执行**：
1. 运行 `QUICK_START_KRONOS.md` 中的5个步骤（5分钟）
2. 确认所有✅输出正常
3. 如有问题，参考 `KRONOS_INTEGRATION.md` 故障排查章节

**由我协助**：
- 如果测试通过，我可以帮你修改GitHub Actions工作流
- 如果遇到错误，提供错误信息我来排查
- 如果需要调整参数（lookback/horizon/sample_count），告诉我目标

---

**状态**: 🟡 等待本地测试验证  
**下次对话**: 提供测试结果，继续GitHub Actions集成
