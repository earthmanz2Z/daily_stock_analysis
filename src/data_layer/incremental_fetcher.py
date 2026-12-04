# -*- coding: utf-8 -*-
"""
Incremental Daily Data Fetcher

Replaces runtime/ directory approach with SQLite-based incremental fetching.
Only fetches data since the last successful update date.
"""

from datetime import datetime, date, timedelta
from typing import List, Dict, Any, Optional
import logging

from .repository import DataRepository

logger = logging.getLogger(__name__)


class IncrementalDataFetcher:
    """
    Fetches daily stock data incrementally from various sources.

    Strategy:
    1. Query DataRepository for last_update_date per stock
    2. Only fetch data after that date
    3. Insert into SQLite
    4. Update last_update_date for next run
    """

    def __init__(self, repository: DataRepository, data_provider=None):
        """
        Args:
            repository: DataRepository instance for persistence
            data_provider: Stock data provider (e.g., AkshareProvider)
        """
        self.repo = repository
        self.data_provider = data_provider

    def fetch_daily_data(
        self,
        stock_id: str,
        start_date: Optional[date] = None,
        end_date: Optional[date] = None
    ) -> bool:
        """
        Fetch daily OHLCV data for a stock, using incremental strategy

        Args:
            stock_id: Stock code (e.g., "000001")
            start_date: Override fetch start date (default: last_update_date + 1)
            end_date: Fetch through this date (default: yesterday)

        Returns:
            True if fetch succeeded, False otherwise
        """
        if self.data_provider is None:
            logger.error("Data provider not configured")
            return False

        try:
            # Determine date range
            if start_date is None:
                # Use incremental strategy: fetch from day after last update
                last_fetch = self.repo.get_last_fetch_date(stock_id)
                if last_fetch:
                    start_date = last_fetch + timedelta(days=1)
                else:
                    # First fetch: go back 1 year
                    start_date = date.today() - timedelta(days=365)

            if end_date is None:
                end_date = date.today() - timedelta(days=1)  # Yesterday

            if start_date > end_date:
                logger.info(f"{stock_id}: Already up to date (last={last_fetch})")
                return True

            logger.info(f"Fetching {stock_id}: {start_date} to {end_date}")

            # Fetch from data provider
            daily_data = self.data_provider.fetch_daily(
                stock_code=stock_id,
                start_date=start_date,
                end_date=end_date
            )

            if not daily_data:
                logger.warning(f"No data returned for {stock_id} in range {start_date}-{end_date}")
                self.repo.update_last_fetch(stock_id, end_date, success=False)
                return False

            # Insert into database
            inserted_count = 0
            for record in daily_data:
                ohlcv = {
                    "open": record.get("open"),
                    "high": record.get("high"),
                    "low": record.get("low"),
                    "close": record.get("close"),
                    "volume": record.get("volume"),
                    "amount": record.get("amount")
                }
                if self.repo.insert_daily_ohlcv(
                    stock_id=stock_id,
                    stock_name=record.get("stock_name"),
                    date_=record.get("date"),
                    ohlcv=ohlcv
                ):
                    inserted_count += 1

            logger.info(f"Inserted {inserted_count} records for {stock_id}")

            # Update last fetch date
            self.repo.update_last_fetch(stock_id, end_date, success=True)

            return True

        except Exception as e:
            logger.error(f"Failed to fetch daily data for {stock_id}: {e}")
            self.repo.update_last_fetch(stock_id, date.today(), success=False)
            return False

    def fetch_batch(
        self,
        stock_ids: List[str],
        parallel: bool = False
    ) -> Dict[str, bool]:
        """
        Fetch data for multiple stocks

        Args:
            stock_ids: List of stock codes
            parallel: Use parallel fetching (requires concurrent.futures)

        Returns:
            Dict mapping stock_id -> fetch_success
        """
        results = {}

        if parallel:
            from concurrent.futures import ThreadPoolExecutor, as_completed

            with ThreadPoolExecutor(max_workers=4) as executor:
                futures = {
                    executor.submit(self.fetch_daily_data, sid): sid
                    for sid in stock_ids
                }

                for future in as_completed(futures):
                    stock_id = futures[future]
                    try:
                        results[stock_id] = future.result()
                    except Exception as e:
                        logger.error(f"Exception fetching {stock_id}: {e}")
                        results[stock_id] = False
        else:
            for stock_id in stock_ids:
                results[stock_id] = self.fetch_daily_data(stock_id)

        return results

    def compute_aggregates(
        self,
        stock_id: str,
        year: int,
        week: Optional[int] = None,
        month: Optional[int] = None
    ) -> bool:
        """
        Compute weekly and/or monthly aggregates after daily data is fetched

        Args:
            stock_id: Stock code
            year: Year for aggregation
            week: Week number (1-53), or None to skip
            month: Month number (1-12), or None to skip

        Returns:
            True if all requested aggregates computed successfully
        """
        success = True

        if week is not None:
            if not self.repo.compute_weekly_aggregate(stock_id, year, week):
                success = False

        if month is not None:
            if not self.repo.compute_monthly_aggregate(stock_id, year, month):
                success = False

        return success
