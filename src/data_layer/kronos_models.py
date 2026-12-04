# -*- coding: utf-8 -*-
"""
Kronos预测数据模型 - 仅保存预测数值，不保存图表
"""

from datetime import datetime, date
from sqlalchemy import Column, Integer, String, Date, DateTime, Text, Index, Float
from sqlalchemy.ext.declarative import declarative_base

Base = declarative_base()


class KronosPrediction(Base):
    """Kronos模型预测结果表 - 每日运行后落盘预测数据"""

    __tablename__ = "kronos_predictions"

    id = Column(Integer, primary_key=True)
    stock_code = Column(String(10), nullable=False)  # 股票代码
    stock_name = Column(String(50), nullable=True)   # 股票名称

    # 预测基准信息
    prediction_date = Column(Date, nullable=False)   # 预测生成日期
    origin_date = Column(Date, nullable=False)       # 原始数据最后日期
    origin_close = Column(Float, nullable=False)     # 原始收盘价

    # Kronos模型配置
    model_name = Column(String(50), default="Kronos-base")
    lookback_bars = Column(Integer, default=400)     # 回溯K线数量
    pred_horizon_bars = Column(Integer, default=30)  # 预测未来30根K线
    sample_count = Column(Integer, default=100)      # 采样次数

    # 预测数据（JSON格式存储完整预测序列）
    # 格式: {"dates": ["2026-12-02", ...], "open": [6.80, ...], "close": [6.85, ...], "high": [...], "low": [...], "volume": [...]}
    prediction_data = Column(Text, nullable=False)

    # 统计摘要（方便快速查询，无需解析JSON）
    pred_close_mean = Column(Float, nullable=True)   # 预测期收盘价均值
    pred_close_max = Column(Float, nullable=True)    # 预测期最高收盘价
    pred_close_min = Column(Float, nullable=True)    # 预测期最低收盘价
    pred_trend = Column(String(20), nullable=True)   # 趋势判断: "上涨"/"下跌"/"震荡"

    # 元数据
    created_at = Column(DateTime, default=datetime.utcnow)
    execution_time_seconds = Column(Float, nullable=True)  # 模型运行耗时

    # 索引
    __table_args__ = (
        Index('ix_kronos_stock_pred_date', 'stock_code', 'prediction_date', unique=True),
        Index('ix_kronos_pred_date', 'prediction_date'),
    )

    def __repr__(self):
        return f"<KronosPrediction {self.stock_code} pred_date={self.prediction_date} origin={self.origin_date}>"
