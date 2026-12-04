# -*- coding: utf-8 -*-
"""
Integration Example: Using the new data layer in daily report generation

This shows how to refactor existing code to use SQLite instead of runtime/ directory.
"""

from datetime import datetime, date
from pathlib import Path
import logging

from src.data_layer import DataRepository, IncrementalDataFetcher, init_database
from src.services.report_aggregator import ReportAggregator

logger = logging.getLogger(__name__)


class DailyStockAnalysisWithDataLayer:
    """
    Refactored daily analysis system using SQLite data layer

    Usage:
        analyzer = DailyStockAnalysisWithDataLayer(db_path="market.db")
        analyzer.run_daily_analysis(stock_ids=["000001", "000858", ...])
    """

    def __init__(
        self,
        db_path: str = "market.db",
        data_provider=None
    ):
        """
        Initialize analyzer with SQLite backend

        Args:
            db_path: Path to SQLite database file
            data_provider: Data provider instance (e.g., AkshareProvider)
        """
        self.db_url = f"sqlite:///{db_path}"
        self.repo = init_database(self.db_url)
        self.data_provider = data_provider
        self.fetcher = IncrementalDataFetcher(self.repo, data_provider)

        logger.info(f"Analyzer initialized with database: {db_path}")

    def fetch_and_store_daily_data(
        self,
        stock_ids: list,
        analysis_date: date = None
    ) -> dict:
        """
        Fetch daily OHLCV data and store in SQLite

        Args:
            stock_ids: List of stock codes
            analysis_date: Date to analyze (default: yesterday)

        Returns:
            Dict with fetch results for each stock
        """
        if analysis_date is None:
            analysis_date = date.today()

        logger.info(f"Starting incremental data fetch for {len(stock_ids)} stocks")

        # Fetch with incremental strategy
        results = self.fetcher.fetch_batch(stock_ids, parallel=True)

        success_count = sum(1 for v in results.values() if v)
        logger.info(f"Daily fetch completed: {success_count}/{len(stock_ids)} successful")

        return results

    def compute_daily_analysis(
        self,
        stock_ids: list,
        analysis_date: date = None
    ) -> dict:
        """
        Run analysis and store technical indicators

        This is where you'd integrate your analysis logic:
        - Technical indicators calculation
        - Signal generation (buy/hold/sell)
        - Score computation
        """
        if analysis_date is None:
            analysis_date = date.today()

        logger.info(f"Computing analysis for {analysis_date}")

        results = {}
        for stock_id in stock_ids:
            try:
                # Get daily OHLCV
                daily_data = self.repo.get_daily_range(
                    stock_id,
                    analysis_date - __import__('datetime').timedelta(days=50),
                    analysis_date
                )

                if not daily_data:
                    logger.warning(f"No data for {stock_id}")
                    results[stock_id] = False
                    continue

                # TODO: Run your analysis logic here
                # Compute MA, RSI, MACD, etc.
                indicators = {
                    "ma5": float(daily_data[-1].close_price),  # Placeholder
                    "ma20": float(daily_data[-1].close_price),
                    "rsi_14": 50.0,  # Placeholder
                    "analysis_signal": "hold",  # Placeholder
                    "analysis_score": 50,  # Placeholder
                    "analysis_reason": "Example analysis"
                }

                # Store indicators in database
                self.repo.insert_technical_indicators(
                    stock_id,
                    analysis_date,
                    indicators
                )
                results[stock_id] = True

            except Exception as e:
                logger.error(f"Analysis failed for {stock_id}: {e}")
                results[stock_id] = False

        return results

    def update_weekly_aggregates(self, year: int, week: int) -> bool:
        """
        Update weekly aggregates (call on Friday or week end)

        Args:
            year: Year
            week: Week number (ISO format)

        Returns:
            True if all stocks updated successfully
        """
        logger.info(f"Updating weekly aggregates for {year}-W{week:02d}")

        # Get all stocks in database
        session = self.repo.get_session()
        stocks = session.query(
            __import__('sqlalchemy').distinct(
                __import__('src.data_layer.models', fromlist=['DailyOHLCV']).DailyOHLCV.stock_id
            )
        ).all()
        session.close()

        success_count = 0
        for stock_row in stocks:
            stock_id = stock_row[0]
            if self.fetcher.compute_aggregates(
                stock_id,
                year=year,
                week=week
            ):
                success_count += 1

        logger.info(f"Weekly aggregates updated: {success_count}/{len(stocks)}")
        return success_count == len(stocks)

    def update_monthly_aggregates(self, year: int, month: int) -> bool:
        """
        Update monthly aggregates (call on month end)

        Args:
            year: Year
            month: Month (1-12)

        Returns:
            True if all stocks updated successfully
        """
        logger.info(f"Updating monthly aggregates for {year}-{month:02d}")

        session = self.repo.get_session()
        stocks = session.query(
            __import__('sqlalchemy').distinct(
                __import__('src.data_layer.models', fromlist=['DailyOHLCV']).DailyOHLCV.stock_id
            )
        ).all()
        session.close()

        success_count = 0
        for stock_row in stocks:
            stock_id = stock_row[0]
            if self.fetcher.compute_aggregates(
                stock_id,
                year=year,
                month=month
            ):
                success_count += 1

        logger.info(f"Monthly aggregates updated: {success_count}/{len(stocks)}")
        return success_count == len(stocks)

    def generate_weekly_report(
        self,
        year: int,
        week: int
    ) -> str:
        """
        Generate weekly report from pre-computed aggregates

        This is FAST because aggregates are pre-computed:
        - Old way: 10-30 seconds (parse all MD files, recalculate)
        - New way: <1 second (SQL query on aggregates table)
        """
        logger.info(f"Generating weekly report for {year}-W{week:02d}")

        # Query aggregates directly from database
        session = self.repo.get_session()
        from src.data_layer.models import WeeklyAggregate

        aggregates = session.query(WeeklyAggregate).filter(
            WeeklyAggregate.year == year,
            WeeklyAggregate.week == week
        ).all()
        session.close()

        if not aggregates:
            logger.warning(f"No aggregates found for {year}-W{week:02d}")
            return ""

        # Build markdown report
        md_lines = [
            f"# 📅 周报 - {year}年 第{week:02d}周",
            "",
            f"**生成时间**: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
            "",
            "## 📊 本周行情汇总",
            "",
            "| 股票代码 | 交易日 | 开盘 | 收盘 | 周涨跌 | 成交量 | 平均评分 | 信号分布 |",
            "|---------|--------|------|------|--------|----------|----------|-----------|",
        ]

        for agg in aggregates:
            week_return = (
                (float(agg.close_price_last) - float(agg.open_price_first)) /
                float(agg.open_price_first) * 100
                if agg.open_price_first
                else 0
            )

            signal_dist = (
                f"🟢{agg.buy_count} 🟡{agg.hold_count} 🔴{agg.sell_count}"
            )

            md_lines.append(
                f"| {agg.stock_id} | {agg.days_analyzed} | "
                f"{agg.open_price_first} | {agg.close_price_last} | "
                f"{week_return:+.2f}% | {agg.volume_total:,} | "
                f"{agg.avg_score or '-'} | {signal_dist} |"
            )

        md_lines.extend([
            "",
            "## 📈 详细分析",
            "*(技术指标和信号分布详见个股报告)*",
            "",
        ])

        report = "\n".join(md_lines)
        logger.info(f"Weekly report generated: {len(report)} chars")

        return report

    def generate_monthly_report(
        self,
        year: int,
        month: int
    ) -> str:
        """
        Generate monthly report from pre-computed aggregates (similarly fast)
        """
        logger.info(f"Generating monthly report for {year}-{month:02d}")

        session = self.repo.get_session()
        from src.data_layer.models import MonthlyAggregate

        aggregates = session.query(MonthlyAggregate).filter(
            MonthlyAggregate.year == year,
            MonthlyAggregate.month == month
        ).all()
        session.close()

        if not aggregates:
            logger.warning(f"No aggregates found for {year}-{month:02d}")
            return ""

        md_lines = [
            f"# 📊 月报 - {year}年 {month}月",
            "",
            f"**生成时间**: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
            "",
            "## 📊 本月行情汇总",
            "",
            "| 股票代码 | 交易日 | 开盘 | 收盘 | 月涨跌 | 成交量 | 平均评分 | 信号分布 |",
            "|---------|--------|------|------|--------|----------|----------|-----------|",
        ]

        for agg in aggregates:
            month_return = float(agg.return_pct) if agg.return_pct else 0

            signal_dist = (
                f"🟢{agg.buy_count} 🟡{agg.hold_count} 🔴{agg.sell_count}"
            )

            md_lines.append(
                f"| {agg.stock_id} | {agg.days_analyzed} | "
                f"{agg.open_price_first} | {agg.close_price_last} | "
                f"{month_return:+.2f}% | {agg.volume_total:,} | "
                f"{agg.avg_score or '-'} | {signal_dist} |"
            )

        md_lines.extend([
            "",
            "## 🎯 本月热点",
            "*(待补充)*",
            "",
        ])

        report = "\n".join(md_lines)
        logger.info(f"Monthly report generated: {len(report)} chars")

        return report


# ==================== Usage Example ====================

if __name__ == "__main__":
    import logging

    logging.basicConfig(level=logging.INFO)

    # Initialize analyzer
    analyzer = DailyStockAnalysisWithDataLayer(
        db_path="market.db",
        data_provider=None  # TODO: inject actual data provider
    )

    # Example: Run daily analysis
    stock_ids = ["000001", "000858", "601988"]

    # 1. Fetch and store daily data (incremental)
    analyzer.fetch_and_store_daily_data(stock_ids)

    # 2. Run analysis (compute technical indicators, signals)
    analyzer.compute_daily_analysis(stock_ids)

    # 3. Update aggregates (if Friday/month-end)
    if date.today().weekday() == 4:  # Friday
        year, week, _ = date.today().isocalendar()
        analyzer.update_weekly_aggregates(year, week)

    if date.today().day == 1:  # Month start (update previous month)
        last_month = date.today().replace(day=1) - __import__('datetime').timedelta(days=1)
        analyzer.update_monthly_aggregates(last_month.year, last_month.month)

    # 4. Generate reports (fast, from pre-computed data)
    year, week, _ = date.today().isocalendar()
    weekly_report = analyzer.generate_weekly_report(year, week)

    print(weekly_report)
