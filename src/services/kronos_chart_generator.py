# -*- coding: utf-8 -*-
"""
Kronos预测图表生成器 - 仅在生成周报/月报时按需生成PNG图表
"""

import json
import logging
from datetime import date
from pathlib import Path
from typing import Dict, List, Optional

import matplotlib.pyplot as plt
import matplotlib.dates as mdates
import pandas as pd

logger = logging.getLogger(__name__)


class KronosChartGenerator:
    """
    Kronos图表生成器

    职责：
    1. 从kronos_predictions表读取预测数据
    2. 结合历史数据生成预测曲线图
    3. 保存为PNG文件（仅在生成周报/月报时调用）
    """

    def __init__(self, output_dir: str = "data/cache/kronos_charts"):
        self.output_dir = Path(output_dir)
        self.output_dir.mkdir(parents=True, exist_ok=True)

    def fetch_latest_prediction(self, db_session, stock_code: str) -> Optional[Dict]:
        """
        获取最新的预测数据

        Args:
            db_session: SQLAlchemy session
            stock_code: 股票代码

        Returns:
            {
                "stock_code": str,
                "stock_name": str,
                "prediction_date": date,
                "origin_date": date,
                "origin_close": float,
                "prediction_data": dict,
                "pred_trend": str
            }
        """
        from src.data_layer.kronos_models import KronosPrediction

        prediction = db_session.query(KronosPrediction).filter_by(
            stock_code=stock_code
        ).order_by(KronosPrediction.prediction_date.desc()).first()

        if not prediction:
            logger.warning(f"No prediction found for {stock_code}")
            return None

        return {
            "stock_code": prediction.stock_code,
            "stock_name": prediction.stock_name,
            "prediction_date": prediction.prediction_date,
            "origin_date": prediction.origin_date,
            "origin_close": prediction.origin_close,
            "prediction_data": json.loads(prediction.prediction_data),
            "pred_trend": prediction.pred_trend,
            "pred_close_mean": prediction.pred_close_mean,
            "pred_close_max": prediction.pred_close_max,
            "pred_close_min": prediction.pred_close_min
        }

    def fetch_historical_data(
        self,
        db_connection,
        stock_code: str,
        end_date: date,
        bars: int = 60
    ) -> pd.DataFrame:
        """
        获取历史数据用于图表展示

        Args:
            db_connection: SQLAlchemy connection
            stock_code: 股票代码
            end_date: 截止日期
            bars: K线数量

        Returns:
            DataFrame with columns: date, close
        """
        query = """
        SELECT date, close
        FROM stock_daily
        WHERE code = ?
          AND date <= ?
        ORDER BY date DESC
        LIMIT ?
        """

        df = pd.read_sql_query(
            query,
            db_connection,
            params=(stock_code, end_date.isoformat(), bars)
        )

        if df.empty:
            logger.warning(f"No historical data for chart: {stock_code}")
            return pd.DataFrame()

        # 反转为升序
        df = df.iloc[::-1].reset_index(drop=True)
        df['date'] = pd.to_datetime(df['date'])

        return df

    def generate_chart(
        self,
        stock_code: str,
        stock_name: str,
        historical_df: pd.DataFrame,
        prediction_data: Dict,
        origin_date: date,
        origin_close: float,
        pred_trend: str,
        output_filename: Optional[str] = None
    ) -> Path:
        """
        生成Kronos预测图表

        Args:
            stock_code: 股票代码
            stock_name: 股票名称
            historical_df: 历史数据DataFrame
            prediction_data: {"dates": [...], "close": [...], ...}
            origin_date: 预测起始日期
            origin_close: 起始收盘价
            pred_trend: 预测趋势
            output_filename: 输出文件名（默认自动生成）

        Returns:
            保存的PNG文件路径
        """
        if output_filename is None:
            output_filename = f"{stock_code}_{origin_date.isoformat()}_kronos_prediction.png"

        output_path = self.output_dir / output_filename

        # 准备预测数据
        pred_dates = pd.to_datetime(prediction_data["dates"])
        pred_close = prediction_data["close"]

        # 创建图表
        plt.figure(figsize=(12, 6))

        # 绘制历史数据
        plt.plot(
            historical_df['date'],
            historical_df['close'],
            label='历史收盘价',
            color='#2E86AB',
            linewidth=2
        )

        # 绘制预测数据
        plt.plot(
            pred_dates,
            pred_close,
            label='Kronos预测',
            color='#A23B72',
            linewidth=2,
            linestyle='--'
        )

        # 标记预测起点
        plt.scatter(
            [pd.Timestamp(origin_date)],
            [origin_close],
            color='#F18F01',
            s=100,
            zorder=5,
            label='预测起点'
        )

        # 添加置信区间（使用±5%作为示例）
        pred_upper = [c * 1.05 for c in pred_close]
        pred_lower = [c * 0.95 for c in pred_close]
        plt.fill_between(
            pred_dates,
            pred_lower,
            pred_upper,
            color='#A23B72',
            alpha=0.1,
            label='预测区间 (±5%)'
        )

        # 格式化
        plt.title(
            f'{stock_name} ({stock_code}) - Kronos 30日预测\n趋势: {pred_trend}',
            fontsize=14,
            fontweight='bold',
            pad=20
        )
        plt.xlabel('日期', fontsize=12)
        plt.ylabel('收盘价 (元)', fontsize=12)

        # 日期格式
        ax = plt.gca()
        ax.xaxis.set_major_formatter(mdates.DateFormatter('%m-%d'))
        ax.xaxis.set_major_locator(mdates.WeekdayLocator(interval=1))
        plt.xticks(rotation=45)

        # 网格和图例
        plt.grid(True, alpha=0.3, linestyle='--')
        plt.legend(loc='best', fontsize=10)

        plt.tight_layout()

        # 保存
        plt.savefig(output_path, dpi=150, bbox_inches='tight')
        plt.close()

        logger.info(f"✅ Chart saved: {output_path}")

        return output_path

    def generate_chart_for_stock(
        self,
        db_connection,
        db_session,
        stock_code: str,
        output_filename: Optional[str] = None
    ) -> Optional[Path]:
        """
        为单只股票生成图表（完整流程）

        Args:
            db_connection: SQLAlchemy connection
            db_session: SQLAlchemy session
            stock_code: 股票代码
            output_filename: 自定义输出文件名

        Returns:
            PNG文件路径，失败返回None
        """
        try:
            # 1. 获取最新预测
            prediction = self.fetch_latest_prediction(db_session, stock_code)
            if not prediction:
                return None

            # 2. 获取历史数据
            historical_df = self.fetch_historical_data(
                db_connection,
                stock_code,
                prediction["origin_date"],
                bars=60
            )

            if historical_df.empty:
                logger.warning(f"Cannot generate chart for {stock_code}: no historical data")
                return None

            # 3. 生成图表
            chart_path = self.generate_chart(
                stock_code=prediction["stock_code"],
                stock_name=prediction["stock_name"],
                historical_df=historical_df,
                prediction_data=prediction["prediction_data"],
                origin_date=prediction["origin_date"],
                origin_close=prediction["origin_close"],
                pred_trend=prediction["pred_trend"],
                output_filename=output_filename
            )

            return chart_path

        except Exception as e:
            logger.error(f"Failed to generate chart for {stock_code}: {e}", exc_info=True)
            return None

    def generate_charts_batch(
        self,
        db_connection,
        db_session,
        stock_codes: List[str]
    ) -> Dict[str, Path]:
        """
        批量生成图表（用于周报/月报）

        Args:
            db_connection: SQLAlchemy connection
            db_session: SQLAlchemy session
            stock_codes: 股票代码列表

        Returns:
            {stock_code: chart_path, ...}
        """
        charts = {}

        for stock_code in stock_codes:
            logger.info(f"Generating chart for {stock_code}")
            chart_path = self.generate_chart_for_stock(
                db_connection,
                db_session,
                stock_code
            )

            if chart_path:
                charts[stock_code] = chart_path

        logger.info(f"✅ Generated {len(charts)}/{len(stock_codes)} charts")

        return charts
