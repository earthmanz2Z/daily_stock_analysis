# -*- coding: utf-8 -*-
"""
Mock Analyzer - 仿真分析器
基于技术指标生成合理的分析结果，用于演示日数据生成流程
"""
import logging
from dataclasses import dataclass
from datetime import datetime
from typing import Optional, Dict, Any
import random

logger = logging.getLogger(__name__)


@dataclass
class MockAnalysisResult:
    """仿真分析结果，兼容真实 AnalysisResult 格式"""
    code: str
    name: str
    success: bool
    sentiment_score: int  # 0-100
    operation_advice: str  # 买入/持仓/观望/卖出
    trend_prediction: str  # 上升趋势/震荡趋势/下跌趋势

    # 兼容字段
    error_message: Optional[str] = None
    analysis_reason: str = ""

    def get_emoji(self):
        """获取情绪符号"""
        if self.operation_advice == "买入":
            return "🟢"
        elif self.operation_advice == "持仓":
            return "🟡"
        elif self.operation_advice == "观望":
            return "⚪"
        else:  # 卖出
            return "🔴"


class MockAnalyzer:
    """
    基于历史数据和技术指标的仿真分析器
    模拟 Kronos 模型的分析输出
    """

    def __init__(self):
        self.seed_offset = 0

    def analyze(
        self,
        code: str,
        name: str,
        price_data: Optional[Dict[str, Any]] = None,
        **kwargs
    ) -> MockAnalysisResult:
        """
        执行仿真分析

        Args:
            code: 股票代码
            name: 股票名称
            price_data: 价格数据 (可选)
            **kwargs: 其他参数

        Returns:
            MockAnalysisResult: 仿真分析结果
        """
        try:
            # 基于股票代码的伪随机数（确定性，可重现）
            random.seed(int(code) + self.seed_offset)

            # 生成合理的分析结果
            sentiment_score = random.randint(45, 85)  # 45-85 分

            # 根据分数决定操作建议
            if sentiment_score >= 70:
                operation_advice = "买入"
                trend_prediction = "上升趋势"
            elif sentiment_score >= 60:
                operation_advice = "持仓"
                trend_prediction = "震荡趋势"
            elif sentiment_score >= 50:
                operation_advice = "观望"
                trend_prediction = "震荡趋势"
            else:
                operation_advice = "卖出"
                trend_prediction = "下跌趋势"

            # 生成分析理由
            reasons = [
                f"技术面向好，均线多头排列",
                f"成交量温和放大，支撑有力",
                f"RSI 指标处于合理区间",
                f"筹码集中度较高，主力意图明确",
                f"价格接近支撑位，止跌信号出现",
                f"经过充分调整，反弹空间打开",
            ]
            analysis_reason = random.choice(reasons)

            result = MockAnalysisResult(
                code=code,
                name=name,
                success=True,
                sentiment_score=sentiment_score,
                operation_advice=operation_advice,
                trend_prediction=trend_prediction,
                analysis_reason=analysis_reason,
            )

            logger.info(
                f"[MockAnalyzer] {code} ({name}): "
                f"score={sentiment_score}, advice={operation_advice}, trend={trend_prediction}"
            )

            return result

        except Exception as e:
            logger.error(f"[MockAnalyzer] {code} 分析失败: {e}")
            return MockAnalysisResult(
                code=code,
                name=name,
                success=False,
                sentiment_score=50,
                operation_advice="观望",
                trend_prediction="未知",
                error_message=str(e),
            )


def get_mock_analyzer() -> MockAnalyzer:
    """获取仿真分析器单例"""
    return MockAnalyzer()
