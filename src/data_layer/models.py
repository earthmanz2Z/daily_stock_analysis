# -*- coding: utf-8 -*-
"""
Data Models - SQLAlchemy ORM for stock analysis persistence

Schema:
- DailyOHLCV: Fact table for daily price data (stock_id, date, OHLCV)
- TechnicalIndicators: Computed indicators per day
- WeeklyAggregate: Pre-computed weekly summaries (avoid recalculation)
- MonthlyAggregate: Pre-computed monthly summaries
"""

from datetime import datetime, date
from typing import Optional
from decimal import Decimal

try:
    from sqlalchemy import Column, Integer, String, Float, Date, DateTime, Numeric, Index
    from sqlalchemy.ext.declarative import declarative_base
except ImportError:
    raise ImportError("sqlalchemy required: pip install sqlalchemy")

Base = declarative_base()


class DailyOHLCV(Base):
    """Fact table: Daily open, high, low, close, volume data"""

    __tablename__ = "daily_ohlcv"

    id = Column(Integer, primary_key=True)
    stock_id = Column(String(10), nullable=False)  # e.g., "000001"
    stock_name = Column(String(50), nullable=True)  # e.g., "平安银行"
    date = Column(Date, nullable=False)

    open_price = Column(Numeric(10, 2), nullable=False)
    high_price = Column(Numeric(10, 2), nullable=False)
    low_price = Column(Numeric(10, 2), nullable=False)
    close_price = Column(Numeric(10, 2), nullable=False)
    volume = Column(Integer, nullable=False)  # in shares
    amount = Column(Numeric(15, 2), nullable=True)  # in CNY

    # Metadata
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    # Composite index for time-series queries
    __table_args__ = (
        Index('ix_stock_date', 'stock_id', 'date', unique=True),
        Index('ix_date', 'date'),
    )

    def __repr__(self):
        return f"<DailyOHLCV {self.stock_id} {self.date} close={self.close_price}>"


class TechnicalIndicators(Base):
    """Daily technical indicators computed at analysis time"""

    __tablename__ = "technical_indicators"

    id = Column(Integer, primary_key=True)
    stock_id = Column(String(10), nullable=False)
    date = Column(Date, nullable=False)

    # Moving averages
    ma5 = Column(Numeric(10, 2), nullable=True)
    ma10 = Column(Numeric(10, 2), nullable=True)
    ma20 = Column(Numeric(10, 2), nullable=True)
    ma50 = Column(Numeric(10, 2), nullable=True)

    # Momentum indicators
    rsi_14 = Column(Numeric(5, 2), nullable=True)  # 0-100
    macd = Column(Numeric(10, 4), nullable=True)
    macd_signal = Column(Numeric(10, 4), nullable=True)

    # Volatility
    atr_14 = Column(Numeric(10, 2), nullable=True)

    # Analysis metadata
    analysis_signal = Column(String(10), nullable=True)  # "buy", "hold", "sell"
    analysis_score = Column(Integer, nullable=True)  # 0-100
    analysis_reason = Column(String(500), nullable=True)
    trend_prediction = Column(String(50), nullable=True)  # "上升趋势", "震荡趋势", "下跌趋势" 等

    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    __table_args__ = (
        Index('ix_tech_stock_date', 'stock_id', 'date', unique=True),
    )

    def __repr__(self):
        return f"<TechnicalIndicators {self.stock_id} {self.date} signal={self.analysis_signal}>"


class WeeklyAggregate(Base):
    """Pre-computed weekly summary - avoids recalculating historical data"""

    __tablename__ = "weekly_aggregate"

    id = Column(Integer, primary_key=True)
    stock_id = Column(String(10), nullable=False)

    # Week identifier (ISO format: YYYY-W##)
    year = Column(Integer, nullable=False)
    week = Column(Integer, nullable=False)  # 1-53

    # Statistics for the week
    days_analyzed = Column(Integer, nullable=False)  # trading days in week

    open_price_first = Column(Numeric(10, 2), nullable=False)
    close_price_last = Column(Numeric(10, 2), nullable=False)
    high_price = Column(Numeric(10, 2), nullable=False)
    low_price = Column(Numeric(10, 2), nullable=False)

    volume_total = Column(Integer, nullable=False)
    amount_total = Column(Numeric(15, 2), nullable=True)

    # Signal distribution
    buy_count = Column(Integer, default=0)
    hold_count = Column(Integer, default=0)
    sell_count = Column(Integer, default=0)

    # Average analysis score
    avg_score = Column(Numeric(5, 2), nullable=True)

    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    __table_args__ = (
        Index('ix_weekly_stock_period', 'stock_id', 'year', 'week', unique=True),
    )

    def __repr__(self):
        return f"<WeeklyAggregate {self.stock_id} {self.year}-W{self.week:02d}>"


class MonthlyAggregate(Base):
    """Pre-computed monthly summary"""

    __tablename__ = "monthly_aggregate"

    id = Column(Integer, primary_key=True)
    stock_id = Column(String(10), nullable=False)

    # Month identifier
    year = Column(Integer, nullable=False)
    month = Column(Integer, nullable=False)  # 1-12

    # Statistics for the month
    days_analyzed = Column(Integer, nullable=False)

    open_price_first = Column(Numeric(10, 2), nullable=False)
    close_price_last = Column(Numeric(10, 2), nullable=False)
    high_price = Column(Numeric(10, 2), nullable=False)
    low_price = Column(Numeric(10, 2), nullable=False)

    volume_total = Column(Integer, nullable=False)
    amount_total = Column(Numeric(15, 2), nullable=True)

    # Signal distribution
    buy_count = Column(Integer, default=0)
    hold_count = Column(Integer, default=0)
    sell_count = Column(Integer, default=0)

    # Average analysis score
    avg_score = Column(Numeric(5, 2), nullable=True)

    # Month-level statistics
    return_pct = Column(Numeric(10, 4), nullable=True)  # (close_last - open_first) / open_first

    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    __table_args__ = (
        Index('ix_monthly_stock_period', 'stock_id', 'year', 'month', unique=True),
    )

    def __repr__(self):
        return f"<MonthlyAggregate {self.stock_id} {self.year}-{self.month:02d}>"


class DataSource(Base):
    """Track data sources and last update timestamps for incremental fetching"""

    __tablename__ = "data_source"

    id = Column(Integer, primary_key=True)
    stock_id = Column(String(10), nullable=False, unique=True)

    # Last successful fetch date
    last_update_date = Column(Date, nullable=True)
    last_update_time = Column(DateTime, nullable=True)

    # Fetch statistics
    fetch_count = Column(Integer, default=0)
    error_count = Column(Integer, default=0)
    last_error = Column(String(500), nullable=True)

    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    def __repr__(self):
        return f"<DataSource {self.stock_id} last_update={self.last_update_date}>"
