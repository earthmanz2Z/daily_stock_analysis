#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
生成Kronos图表并集成到周报/月报

使用方式:
    # 为所有4只股票生成图表
    python generate_kronos_charts.py

    # 仅生成特定股票的图表
    python generate_kronos_charts.py --stocks 000009,600703
"""

import sys
import argparse
import logging
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from src.services.kronos_chart_generator import KronosChartGenerator

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s | %(levelname)-8s | %(message)s'
)
logger = logging.getLogger(__name__)

TARGET_STOCKS = ["000009", "000049", "002340", "600703"]


def main():
    parser = argparse.ArgumentParser(description="生成Kronos预测图表")
    parser.add_argument(
        "--db-path",
        type=str,
        default="data/stock_analysis.db",
        help="数据库路径"
    )
    parser.add_argument(
        "--output-dir",
        type=str,
        default="data/cache/kronos_charts",
        help="图表输出目录"
    )
    parser.add_argument(
        "--stocks",
        type=str,
        default=None,
        help="股票代码（逗号分隔），默认全部"
    )

    args = parser.parse_args()

    # 解析股票代码
    if args.stocks:
        stock_codes = [s.strip() for s in args.stocks.split(",")]
    else:
        stock_codes = TARGET_STOCKS

    logger.info(f"🎨 Generating Kronos charts for {len(stock_codes)} stocks")

    # 连接数据库
    db_path = Path(args.db_path)
    if not db_path.exists():
        logger.error(f"❌ Database not found: {db_path}")
        return 1

    db_url = f"sqlite:///{db_path}"
    engine = create_engine(db_url, echo=False)
    Session = sessionmaker(bind=engine)
    session = Session()
    connection = engine.raw_connection()

    try:
        # 初始化图表生成器
        generator = KronosChartGenerator(output_dir=args.output_dir)

        # 批量生成图表
        charts = generator.generate_charts_batch(
            db_connection=connection,
            db_session=session,
            stock_codes=stock_codes
        )

        # 输出结果
        logger.info(f"\n{'='*70}")
        logger.info(f"📊 Chart Generation Summary")
        logger.info(f"{'='*70}")

        for stock_code, chart_path in charts.items():
            logger.info(f"{stock_code}: {chart_path.name}")

        logger.info(f"\n✅ Generated {len(charts)} charts in {args.output_dir}")

        return 0

    except Exception as e:
        logger.error(f"❌ Fatal error: {e}", exc_info=True)
        return 1

    finally:
        connection.close()
        session.close()
        engine.dispose()


if __name__ == "__main__":
    sys.exit(main())
