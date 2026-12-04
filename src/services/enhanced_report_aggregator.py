# -*- coding: utf-8 -*-
"""
周报/月报聚合器 - 增强版，包含Kronos预测图表
"""

from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Dict, List, Optional
import logging

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from src.services.kronos_chart_generator import KronosChartGenerator

logger = logging.getLogger(__name__)


def generate_weekly_report_with_kronos(
    db_path: str,
    year: int,
    week: int,
    stock_codes: List[str],
    output_dir: str = "reports/weekly"
) -> Path:
    """
    生成包含Kronos预测图表的周报

    Args:
        db_path: 数据库路径
        year: 年份
        week: 周数 (ISO week)
        stock_codes: 股票代码列表
        output_dir: 输出目录

    Returns:
        生成的周报Markdown文件路径
    """
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    report_filename = f"weekly_report_{year}_W{week:02d}.md"
    report_path = output_dir / report_filename

    logger.info(f"Generating weekly report: {report_filename}")

    # 连接数据库
    db_url = f"sqlite:///{db_path}"
    engine = create_engine(db_url, echo=False)
    Session = sessionmaker(bind=engine)
    session = Session()
    connection = engine.raw_connection()

    try:
        # 1. 生成Kronos图表
        logger.info("Generating Kronos charts...")
        chart_generator = KronosChartGenerator()
        charts = chart_generator.generate_charts_batch(
            db_connection=connection,
            db_session=session,
            stock_codes=stock_codes
        )

        # 2. 查询周度数据
        # TODO: 从数据库查询本周的分析数据

        # 3. 生成Markdown报告
        with open(report_path, 'w', encoding='utf-8') as f:
            f.write(f"# {year}年第{week}周 股票分析周报\n\n")
            f.write(f"**生成时间**: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n\n")
            f.write(f"---\n\n")

            f.write(f"## 📊 Kronos模型预测\n\n")

            for stock_code in stock_codes:
                # 获取预测数据
                from src.data_layer.kronos_models import KronosPrediction
                prediction = session.query(KronosPrediction).filter_by(
                    stock_code=stock_code
                ).order_by(KronosPrediction.prediction_date.desc()).first()

                if prediction:
                    f.write(f"### {prediction.stock_name} ({stock_code})\n\n")
                    f.write(f"- **预测日期**: {prediction.prediction_date}\n")
                    f.write(f"- **起始收盘价**: {prediction.origin_close:.2f} 元\n")
                    f.write(f"- **预测趋势**: {prediction.pred_trend}\n")
                    f.write(f"- **预测收盘价范围**: {prediction.pred_close_min:.2f} - {prediction.pred_close_max:.2f} 元\n\n")

                    # 嵌入图表
                    if stock_code in charts:
                        chart_rel_path = Path(charts[stock_code]).relative_to(output_dir.parent)
                        f.write(f"![{prediction.stock_name}预测曲线](../{chart_rel_path})\n\n")

                    f.write(f"---\n\n")

        logger.info(f"✅ Weekly report saved: {report_path}")
        return report_path

    finally:
        connection.close()
        session.close()
        engine.dispose()


def generate_monthly_report_with_kronos(
    db_path: str,
    year: int,
    month: int,
    stock_codes: List[str],
    output_dir: str = "reports/monthly"
) -> Path:
    """
    生成包含Kronos预测图表的月报

    Args:
        db_path: 数据库路径
        year: 年份
        month: 月份
        stock_codes: 股票代码列表
        output_dir: 输出目录

    Returns:
        生成的月报Markdown文件路径
    """
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    report_filename = f"monthly_report_{year}_{month:02d}.md"
    report_path = output_dir / report_filename

    logger.info(f"Generating monthly report: {report_filename}")

    # 连接数据库
    db_url = f"sqlite:///{db_path}"
    engine = create_engine(db_url, echo=False)
    Session = sessionmaker(bind=engine)
    session = Session()
    connection = engine.raw_connection()

    try:
        # 1. 生成Kronos图表
        logger.info("Generating Kronos charts...")
        chart_generator = KronosChartGenerator()
        charts = chart_generator.generate_charts_batch(
            db_connection=connection,
            db_session=session,
            stock_codes=stock_codes
        )

        # 2. 查询月度数据
        # TODO: 从数据库查询本月的分析数据

        # 3. 生成Markdown报告
        with open(report_path, 'w', encoding='utf-8') as f:
            f.write(f"# {year}年{month}月 股票分析月报\n\n")
            f.write(f"**生成时间**: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n\n")
            f.write(f"---\n\n")

            f.write(f"## 📊 Kronos模型预测\n\n")

            for stock_code in stock_codes:
                # 获取预测数据
                from src.data_layer.kronos_models import KronosPrediction
                prediction = session.query(KronosPrediction).filter_by(
                    stock_code=stock_code
                ).order_by(KronosPrediction.prediction_date.desc()).first()

                if prediction:
                    f.write(f"### {prediction.stock_name} ({stock_code})\n\n")
                    f.write(f"- **预测日期**: {prediction.prediction_date}\n")
                    f.write(f"- **起始收盘价**: {prediction.origin_close:.2f} 元\n")
                    f.write(f"- **预测趋势**: {prediction.pred_trend}\n")
                    f.write(f"- **预测收盘价范围**: {prediction.pred_close_min:.2f} - {prediction.pred_close_max:.2f} 元\n\n")

                    # 嵌入图表
                    if stock_code in charts:
                        chart_rel_path = Path(charts[stock_code]).relative_to(output_dir.parent)
                        f.write(f"![{prediction.stock_name}预测曲线](../{chart_rel_path})\n\n")

                    f.write(f"---\n\n")

        logger.info(f"✅ Monthly report saved: {report_path}")
        return report_path

    finally:
        connection.close()
        session.close()
        engine.dispose()
