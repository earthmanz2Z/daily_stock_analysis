# -*- coding: utf-8 -*-
"""
Data Repository - Query and mutation layer for stock analysis data

Handles:
- Incremental data insertion (avoid duplicates)
- Queries for daily/weekly/monthly aggregates
- Pre-computation of rollup tables
"""

from datetime import datetime, date
from typing import List, Optional, Dict, Any
from decimal import Decimal
import logging

try:
    from sqlalchemy import create_engine, func, and_
    from sqlalchemy.orm import sessionmaker, Session
except ImportError:
    raise ImportError("sqlalchemy required: pip install sqlalchemy")

from .models import Base, DailyOHLCV, TechnicalIndicators, WeeklyAggregate, MonthlyAggregate, DataSource

logger = logging.getLogger(__name__)


class DataRepository:
    """Central data access layer for stock analysis persistence"""

    def __init__(self, db_url: str = "sqlite:///market.db"):
        """
        Initialize repository with SQLite database

        Args:
            db_url: SQLAlchemy database URL (default: local SQLite)
                   For PostgreSQL: "postgresql://user:pass@localhost/dbname"
        """
        self.engine = create_engine(db_url, echo=False)
        self.SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=self.engine)

        # Create all tables
        Base.metadata.create_all(self.engine)
        logger.info(f"Database initialized: {db_url}")

    def get_session(self) -> Session:
        """Get a new database session"""
        return self.SessionLocal()

    # ==================== Daily OHLCV Operations ====================

    def insert_daily_ohlcv(
        self,
        stock_id: str,
        stock_name: str,
        date_: date,
        ohlcv: Dict[str, Any]
    ) -> bool:
        """
        Insert or update daily OHLCV data (idempotent)

        Args:
            stock_id: Stock code (e.g., "000001")
            stock_name: Stock name
            date_: Trading date
            ohlcv: Dict with keys: open, high, low, close, volume, (optional: amount)

        Returns:
            True if inserted/updated, False if error
        """
        session = self.get_session()
        try:
            existing = session.query(DailyOHLCV).filter(
                and_(
                    DailyOHLCV.stock_id == stock_id,
                    DailyOHLCV.date == date_
                )
            ).first()

            if existing:
                # Update existing record
                existing.open_price = Decimal(str(ohlcv["open"]))
                existing.high_price = Decimal(str(ohlcv["high"]))
                existing.low_price = Decimal(str(ohlcv["low"]))
                existing.close_price = Decimal(str(ohlcv["close"]))
                existing.volume = int(ohlcv["volume"])
                existing.amount = Decimal(str(ohlcv.get("amount", 0)))
                existing.stock_name = stock_name
                existing.updated_at = datetime.utcnow()
            else:
                # Insert new record
                record = DailyOHLCV(
                    stock_id=stock_id,
                    stock_name=stock_name,
                    date=date_,
                    open_price=Decimal(str(ohlcv["open"])),
                    high_price=Decimal(str(ohlcv["high"])),
                    low_price=Decimal(str(ohlcv["low"])),
                    close_price=Decimal(str(ohlcv["close"])),
                    volume=int(ohlcv["volume"]),
                    amount=Decimal(str(ohlcv.get("amount", 0)))
                )
                session.add(record)

            session.commit()
            return True
        except Exception as e:
            session.rollback()
            logger.error(f"Failed to insert OHLCV {stock_id} {date_}: {e}")
            return False
        finally:
            session.close()

    def get_daily_range(
        self,
        stock_id: str,
        start_date: date,
        end_date: date
    ) -> List[DailyOHLCV]:
        """Get daily OHLCV data for a date range"""
        session = self.get_session()
        try:
            records = session.query(DailyOHLCV).filter(
                and_(
                    DailyOHLCV.stock_id == stock_id,
                    DailyOHLCV.date >= start_date,
                    DailyOHLCV.date <= end_date
                )
            ).order_by(DailyOHLCV.date).all()
            return records
        finally:
            session.close()

    # ==================== Technical Indicators ====================

    def insert_technical_indicators(
        self,
        stock_id: str,
        date_: date,
        indicators: Dict[str, Any]
    ) -> bool:
        """
        Insert or update technical indicators for a date

        Args:
            stock_id: Stock code
            date_: Trading date
            indicators: Dict with optional keys: ma5, ma10, ma20, ma50, rsi_14, macd, atr_14,
                       analysis_signal, analysis_score, analysis_reason
        """
        session = self.get_session()
        try:
            existing = session.query(TechnicalIndicators).filter(
                and_(
                    TechnicalIndicators.stock_id == stock_id,
                    TechnicalIndicators.date == date_
                )
            ).first()

            if existing:
                for key, value in indicators.items():
                    if hasattr(existing, key):
                        setattr(existing, key, value)
                existing.updated_at = datetime.utcnow()
            else:
                record = TechnicalIndicators(
                    stock_id=stock_id,
                    date=date_,
                    **indicators
                )
                session.add(record)

            session.commit()
            return True
        except Exception as e:
            session.rollback()
            logger.error(f"Failed to insert indicators {stock_id} {date_}: {e}")
            return False
        finally:
            session.close()

    # ==================== Weekly/Monthly Aggregates ====================

    def compute_weekly_aggregate(
        self,
        stock_id: str,
        year: int,
        week: int
    ) -> bool:
        """
        Compute and store weekly aggregate from daily data

        Only call this after all daily data for the week is inserted.
        """
        session = self.get_session()
        try:
            # Query daily data for this week
            daily_records = session.query(DailyOHLCV).filter(
                and_(
                    DailyOHLCV.stock_id == stock_id,
                    func.strftime('%Y', DailyOHLCV.date) == str(year),
                    func.strftime('%W', DailyOHLCV.date) == str(week)
                )
            ).order_by(DailyOHLCV.date).all()

            if not daily_records:
                logger.warning(f"No daily data for {stock_id} {year}-W{week:02d}")
                return False

            # Aggregate daily indicators
            tech_records = session.query(TechnicalIndicators).filter(
                and_(
                    TechnicalIndicators.stock_id == stock_id,
                    func.strftime('%Y', TechnicalIndicators.date) == str(year),
                    func.strftime('%W', TechnicalIndicators.date) == str(week)
                )
            ).all()

            # Compute statistics
            buy_count = sum(1 for r in tech_records if r.analysis_signal == "buy")
            hold_count = sum(1 for r in tech_records if r.analysis_signal == "hold")
            sell_count = sum(1 for r in tech_records if r.analysis_signal == "sell")

            avg_score = None
            scores = [r.analysis_score for r in tech_records if r.analysis_score]
            if scores:
                avg_score = Decimal(str(sum(scores) / len(scores)))

            volume_total = sum(r.volume for r in daily_records)
            amount_total = sum(r.amount or 0 for r in daily_records)

            # Insert or update aggregate
            existing = session.query(WeeklyAggregate).filter(
                and_(
                    WeeklyAggregate.stock_id == stock_id,
                    WeeklyAggregate.year == year,
                    WeeklyAggregate.week == week
                )
            ).first()

            if existing:
                existing.days_analyzed = len(daily_records)
                existing.open_price_first = daily_records[0].open_price
                existing.close_price_last = daily_records[-1].close_price
                existing.high_price = max(r.high_price for r in daily_records)
                existing.low_price = min(r.low_price for r in daily_records)
                existing.volume_total = volume_total
                existing.amount_total = amount_total
                existing.buy_count = buy_count
                existing.hold_count = hold_count
                existing.sell_count = sell_count
                existing.avg_score = avg_score
                existing.updated_at = datetime.utcnow()
            else:
                aggregate = WeeklyAggregate(
                    stock_id=stock_id,
                    year=year,
                    week=week,
                    days_analyzed=len(daily_records),
                    open_price_first=daily_records[0].open_price,
                    close_price_last=daily_records[-1].close_price,
                    high_price=max(r.high_price for r in daily_records),
                    low_price=min(r.low_price for r in daily_records),
                    volume_total=volume_total,
                    amount_total=amount_total,
                    buy_count=buy_count,
                    hold_count=hold_count,
                    sell_count=sell_count,
                    avg_score=avg_score
                )
                session.add(aggregate)

            session.commit()
            logger.info(f"Weekly aggregate computed: {stock_id} {year}-W{week:02d}")
            return True
        except Exception as e:
            session.rollback()
            logger.error(f"Failed to compute weekly aggregate: {e}")
            return False
        finally:
            session.close()

    def compute_monthly_aggregate(
        self,
        stock_id: str,
        year: int,
        month: int
    ) -> bool:
        """Compute and store monthly aggregate from daily data"""
        session = self.get_session()
        try:
            daily_records = session.query(DailyOHLCV).filter(
                and_(
                    DailyOHLCV.stock_id == stock_id,
                    func.strftime('%Y', DailyOHLCV.date) == str(year),
                    func.strftime('%m', DailyOHLCV.date) == str(month).zfill(2)
                )
            ).order_by(DailyOHLCV.date).all()

            if not daily_records:
                return False

            tech_records = session.query(TechnicalIndicators).filter(
                and_(
                    TechnicalIndicators.stock_id == stock_id,
                    func.strftime('%Y', TechnicalIndicators.date) == str(year),
                    func.strftime('%m', TechnicalIndicators.date) == str(month).zfill(2)
                )
            ).all()

            buy_count = sum(1 for r in tech_records if r.analysis_signal == "buy")
            hold_count = sum(1 for r in tech_records if r.analysis_signal == "hold")
            sell_count = sum(1 for r in tech_records if r.analysis_signal == "sell")

            avg_score = None
            scores = [r.analysis_score for r in tech_records if r.analysis_score]
            if scores:
                avg_score = Decimal(str(sum(scores) / len(scores)))

            volume_total = sum(r.volume for r in daily_records)
            amount_total = sum(r.amount or 0 for r in daily_records)

            open_first = daily_records[0].open_price
            close_last = daily_records[-1].close_price
            return_pct = (close_last - open_first) / open_first * 100 if open_first else None

            existing = session.query(MonthlyAggregate).filter(
                and_(
                    MonthlyAggregate.stock_id == stock_id,
                    MonthlyAggregate.year == year,
                    MonthlyAggregate.month == month
                )
            ).first()

            if existing:
                existing.days_analyzed = len(daily_records)
                existing.open_price_first = open_first
                existing.close_price_last = close_last
                existing.high_price = max(r.high_price for r in daily_records)
                existing.low_price = min(r.low_price for r in daily_records)
                existing.volume_total = volume_total
                existing.amount_total = amount_total
                existing.buy_count = buy_count
                existing.hold_count = hold_count
                existing.sell_count = sell_count
                existing.avg_score = avg_score
                existing.return_pct = return_pct
                existing.updated_at = datetime.utcnow()
            else:
                aggregate = MonthlyAggregate(
                    stock_id=stock_id,
                    year=year,
                    month=month,
                    days_analyzed=len(daily_records),
                    open_price_first=open_first,
                    close_price_last=close_last,
                    high_price=max(r.high_price for r in daily_records),
                    low_price=min(r.low_price for r in daily_records),
                    volume_total=volume_total,
                    amount_total=amount_total,
                    buy_count=buy_count,
                    hold_count=hold_count,
                    sell_count=sell_count,
                    avg_score=avg_score,
                    return_pct=return_pct
                )
                session.add(aggregate)

            session.commit()
            logger.info(f"Monthly aggregate computed: {stock_id} {year}-{month:02d}")
            return True
        except Exception as e:
            session.rollback()
            logger.error(f"Failed to compute monthly aggregate: {e}")
            return False
        finally:
            session.close()

    def get_weekly_aggregate(
        self,
        stock_id: str,
        year: int,
        week: int
    ) -> Optional[WeeklyAggregate]:
        """Retrieve pre-computed weekly aggregate"""
        session = self.get_session()
        try:
            aggregate = session.query(WeeklyAggregate).filter(
                and_(
                    WeeklyAggregate.stock_id == stock_id,
                    WeeklyAggregate.year == year,
                    WeeklyAggregate.week == week
                )
            ).first()
            return aggregate
        finally:
            session.close()

    def get_monthly_aggregate(
        self,
        stock_id: str,
        year: int,
        month: int
    ) -> Optional[MonthlyAggregate]:
        """Retrieve pre-computed monthly aggregate"""
        session = self.get_session()
        try:
            aggregate = session.query(MonthlyAggregate).filter(
                and_(
                    MonthlyAggregate.stock_id == stock_id,
                    MonthlyAggregate.year == year,
                    MonthlyAggregate.month == month
                )
            ).first()
            return aggregate
        finally:
            session.close()

    # ==================== Data Source Tracking ====================

    def update_last_fetch(
        self,
        stock_id: str,
        last_date: date,
        success: bool = True
    ) -> None:
        """Track last successful fetch for incremental updates"""
        session = self.get_session()
        try:
            existing = session.query(DataSource).filter(
                DataSource.stock_id == stock_id
            ).first()

            if existing:
                existing.last_update_date = last_date
                existing.last_update_time = datetime.utcnow()
                if success:
                    existing.fetch_count += 1
                    existing.error_count = 0
                    existing.last_error = None
                else:
                    existing.error_count += 1
            else:
                source = DataSource(
                    stock_id=stock_id,
                    last_update_date=last_date,
                    last_update_time=datetime.utcnow(),
                    fetch_count=1 if success else 0,
                    error_count=0 if success else 1
                )
                session.add(source)

            session.commit()
        except Exception as e:
            session.rollback()
            logger.error(f"Failed to update last fetch: {e}")
        finally:
            session.close()

    def get_last_fetch_date(self, stock_id: str) -> Optional[date]:
        """Get last successful fetch date for incremental fetching"""
        session = self.get_session()
        try:
            source = session.query(DataSource).filter(
                DataSource.stock_id == stock_id
            ).first()
            return source.last_update_date if source else None
        finally:
            session.close()
