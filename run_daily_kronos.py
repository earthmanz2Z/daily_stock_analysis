#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
集成脚本：每日运行Kronos预测并保存数据

使用方式:
    # 运行今天的预测
    python run_daily_kronos.py

    # 运行指定日期的预测
    python run_daily_kronos.py --date 2026-12-01

    # 仅测试（不保存数据库）
    python run_daily_kronos.py --dry-run
"""

import sys
import os
import argparse
import logging
from datetime import date, datetime
from pathlib import Path

# 添加项目根目录到路径
sys.path.insert(0, str(Path(__file__).parent))

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from src.services.kronos_runner import KronosRunner
from src.data_layer.kronos_models import Base as KronosBase
from src.services.resource_limiter import ResourceLimiter, get_resource_limits

# 配置日志
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s | %(levelname)-8s | %(name)s | %(message)s',
    datefmt='%Y-%m-%d %H:%M:%S'
)
logger = logging.getLogger(__name__)


# 4只目标股票
TARGET_STOCKS = [
    ("000009", "中国宝安"),
    ("000049", "德赛电池"),
    ("002340", "格林美"),
    ("600703", "三安光电"),
]


def main():
    parser = argparse.ArgumentParser(description="运行Kronos每日预测")
    parser.add_argument(
        "--date",
        type=str,
        default=None,
        help="预测日期 (YYYY-MM-DD)，默认今天"
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="测试运行（不保存数据库）"
    )
    parser.add_argument(
        "--db-path",
        type=str,
        default="data/stock_analysis.db",
        help="数据库路径"
    )
    parser.add_argument(
        "--lookback",
        type=int,
        default=400,
        help="回溯K线数量"
    )
    parser.add_argument(
        "--horizon",
        type=int,
        default=30,
        help="预测未来K线数量"
    )
    parser.add_argument(
        "--sample-count",
        type=int,
        default=100,
        help="Kronos采样次数"
    )
    parser.add_argument(
        "--device",
        type=str,
        default="cpu",
        choices=["cpu", "cuda"],
        help="运行设备"
    )

    args = parser.parse_args()

    # 解析日期
    if args.date:
        prediction_date = datetime.strptime(args.date, "%Y-%m-%d").date()
    else:
        prediction_date = date.today()

    logger.info(f"\n{'='*70}")
    logger.info(f"🚀 Kronos Daily Prediction Runner")
    logger.info(f"{'='*70}")
    logger.info(f"Prediction Date: {prediction_date}")
    logger.info(f"Target Stocks: {len(TARGET_STOCKS)}")
    logger.info(f"Lookback: {args.lookback} bars")
    logger.info(f"Horizon: {args.horizon} bars")
    logger.info(f"Device: {args.device}")
    logger.info(f"Dry Run: {args.dry_run}")
    logger.info(f"{'='*70}\n")

    # 连接数据库
    db_path = Path(args.db_path)
    if not db_path.exists():
        logger.error(f"❌ Database not found: {db_path}")
        return 1

    db_url = f"sqlite:///{db_path}"
    engine = create_engine(db_url, echo=False)

    # 创建kronos_predictions表（如果不存在）
    logger.info("Ensuring kronos_predictions table exists...")
    KronosBase.metadata.create_all(engine)

    # 创建session
    Session = sessionmaker(bind=engine)
    session = Session()
    connection = engine.raw_connection()

    try:
        # 获取资源限制配置
        limits = get_resource_limits()

        # 初始化资源限制器
        limiter = ResourceLimiter(
            max_memory_mb=limits["max_memory_mb"],
            max_cpu_percent=limits["max_cpu_percent"],
            timeout_seconds=limits["timeout_seconds"],
            enable_strict_mode=limits["enable_strict_mode"]
        )
        limiter.start_monitoring()
        logger.info(f"Resource limits: {limits}")

        # 初始化Kronos运行器
        runner = KronosRunner(
            kronos_path="/opt/family-a-share/Kronos",
            model_name="Kronos-base",
            tokenizer_name="Kronos-Tokenizer-base",
            lookback_bars=args.lookback,
            pred_horizon_bars=args.horizon,
            sample_count=args.sample_count,
            device=args.device
        )

        # 运行预测
        if args.dry_run:
            logger.info("⚠️  DRY RUN MODE - Results will NOT be saved\n")

        results = runner.run_daily_predictions(
            db_connection=connection,
            db_session=session if not args.dry_run else None,
            stock_codes=TARGET_STOCKS,
            prediction_date=prediction_date
        )

        # 检查最终资源状态
        if not limiter.check_resources():
            logger.warning("⚠️ Resource limits reached during execution")

        # 输出统计
        stats = limiter.get_stats()
        logger.info(f"\n{'='*70}")
        logger.info(f"📊 Resource Usage")
        logger.info(f"{'='*70}")
        logger.info(f"Memory: {stats['memory_mb']:.1f} MB")
        logger.info(f"CPU: {stats['cpu_percent']:.1f}%")
        logger.info(f"Elapsed: {stats['elapsed_seconds']:.1f}s")

        # 输出汇总
        logger.info(f"\n{'='*70}")
        logger.info(f"📊 Prediction Summary")
        logger.info(f"{'='*70}")

        for result in results:
            logger.info(f"\n{result['stock_code']} ({result['stock_name']})")
            logger.info(f"  Origin: {result['origin_date']}, Close: {result['origin_close']:.2f}")
            logger.info(f"  Trend: {result['pred_trend']}")
            logger.info(f"  Close Range: {result['pred_close_min']:.2f} - {result['pred_close_max']:.2f}")
            logger.info(f"  Execution: {result['execution_time_seconds']:.2f}s")

        if not args.dry_run:
            logger.info(f"\n✅ All predictions saved to database: {db_path}")

        return 0

    except Exception as e:
        logger.error(f"\n❌ Fatal error: {e}", exc_info=True)
        return 1

    finally:
        connection.close()
        session.close()
        engine.dispose()


if __name__ == "__main__":
    sys.exit(main())
