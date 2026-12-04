# -*- coding: utf-8 -*-
"""
Reports API Endpoints - 周报和月报查询接口

提供周报/月报的查询、列表、导出等功能
"""

from fastapi import APIRouter, Query, HTTPException, Path
from typing import List, Optional, Dict, Any
from datetime import date, datetime
from pathlib import Path as PathLib
import json
import logging
from pydantic import BaseModel

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/v1/reports", tags=["reports"])


class ReportMeta(BaseModel):
    """报告元数据"""
    report_id: str
    report_type: str  # "daily", "weekly", "monthly"
    period: str
    generated_at: str
    trading_days: int
    stock_count: int
    signal_distribution: Dict[str, int]
    avg_score: float
    file_path: str


class ReportContent(BaseModel):
    """报告内容"""
    meta: ReportMeta
    content: str  # Markdown 内容


class ReportListItem(BaseModel):
    """报告列表项"""
    report_type: str
    period: str
    file_name: str
    generated_at: str


@router.get("/weekly/{year}/{week}")
async def get_weekly_report(
    year: int = Path(..., ge=2020, le=2050),
    week: int = Path(..., ge=1, le=53),
) -> ReportContent:
    """
    获取周报

    Args:
        year: 年份
        week: 周数 (1-53)

    Returns:
        周报内容和元数据
    """
    try:
        file_path = PathLib("reports/weekly") / f"weekly_report_{year}_W{week:02d}.md"

        if not file_path.exists():
            raise HTTPException(
                status_code=404,
                detail=f"周报不存在: {year}年第{week}周"
            )

        # 读取报告内容
        with open(file_path, "r", encoding="utf-8") as f:
            content = f.read()

        # 提取元数据
        meta = _extract_report_metadata(content, "weekly", f"{year}-W{week:02d}")

        return ReportContent(
            meta=meta,
            content=content
        )
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"获取周报失败: {e}")
        raise HTTPException(status_code=500, detail=f"获取周报失败: {str(e)}")


@router.get("/monthly/{year}/{month}")
async def get_monthly_report(
    year: int = Path(..., ge=2020, le=2050),
    month: int = Path(..., ge=1, le=12),
) -> ReportContent:
    """
    获取月报

    Args:
        year: 年份
        month: 月份 (1-12)

    Returns:
        月报内容和元数据
    """
    try:
        file_path = PathLib("reports/monthly") / f"monthly_report_{year}_{month:02d}.md"

        if not file_path.exists():
            raise HTTPException(
                status_code=404,
                detail=f"月报不存在: {year}年{month}月"
            )

        # 读取报告内容
        with open(file_path, "r", encoding="utf-8") as f:
            content = f.read()

        # 提取元数据
        meta = _extract_report_metadata(content, "monthly", f"{year}-{month:02d}")

        return ReportContent(
            meta=meta,
            content=content
        )
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"获取月报失败: {e}")
        raise HTTPException(status_code=500, detail=f"获取月报失败: {str(e)}")


@router.get("/list")
async def list_reports(
    report_type: Optional[str] = Query(None, description="报告类型: daily, weekly, monthly, 或 all"),
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
) -> Dict[str, Any]:
    """
    列出可用的报告

    Args:
        report_type: 报告类型筛选
        limit: 返回数量上限
        offset: 偏移量

    Returns:
        报告列表和总数
    """
    try:
        reports = []

        if report_type in [None, "weekly", "all"]:
            weekly_dir = PathLib("reports/weekly")
            if weekly_dir.exists():
                for f in sorted(weekly_dir.glob("weekly_report_*.md"), reverse=True):
                    reports.append({
                        "report_type": "weekly",
                        "file_name": f.name,
                        "period": _extract_period_from_filename(f.name),
                        "generated_at": datetime.fromtimestamp(f.stat().st_mtime).isoformat(),
                    })

        if report_type in [None, "monthly", "all"]:
            monthly_dir = PathLib("reports/monthly")
            if monthly_dir.exists():
                for f in sorted(monthly_dir.glob("monthly_report_*.md"), reverse=True):
                    reports.append({
                        "report_type": "monthly",
                        "file_name": f.name,
                        "period": _extract_period_from_filename(f.name),
                        "generated_at": datetime.fromtimestamp(f.stat().st_mtime).isoformat(),
                    })

        # 按生成时间排序
        reports.sort(key=lambda x: x["generated_at"], reverse=True)

        # 分页
        total = len(reports)
        paginated = reports[offset:offset + limit]

        return {
            "total": total,
            "count": len(paginated),
            "offset": offset,
            "limit": limit,
            "reports": paginated,
        }
    except Exception as e:
        logger.error(f"列出报告失败: {e}")
        raise HTTPException(status_code=500, detail=f"列出报告失败: {str(e)}")


@router.get("/latest/weekly")
async def get_latest_weekly_report() -> ReportContent:
    """获取最新的周报"""
    try:
        weekly_dir = PathLib("reports/weekly")
        if not weekly_dir.exists():
            raise HTTPException(status_code=404, detail="无可用的周报")

        # 获取最新的文件
        files = sorted(weekly_dir.glob("weekly_report_*.md"), reverse=True)
        if not files:
            raise HTTPException(status_code=404, detail="无可用的周报")

        latest_file = files[0]
        file_name = latest_file.name  # weekly_report_2026_W45.md

        # 解析年周数
        import re
        match = re.search(r"(\d{4})_W(\d{2})", file_name)
        if not match:
            raise HTTPException(status_code=404, detail="无法解析周报文件")

        year = int(match.group(1))
        week = int(match.group(2))

        return await get_weekly_report(year, week)
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"获取最新周报失败: {e}")
        raise HTTPException(status_code=500, detail=f"获取最新周报失败: {str(e)}")


@router.get("/latest/monthly")
async def get_latest_monthly_report() -> ReportContent:
    """获取最新的月报"""
    try:
        monthly_dir = PathLib("reports/monthly")
        if not monthly_dir.exists():
            raise HTTPException(status_code=404, detail="无可用的月报")

        # 获取最新的文件
        files = sorted(monthly_dir.glob("monthly_report_*.md"), reverse=True)
        if not files:
            raise HTTPException(status_code=404, detail="无可用的月报")

        latest_file = files[0]
        file_name = latest_file.name  # monthly_report_2026_11.md

        # 解析年月份
        import re
        match = re.search(r"(\d{4})_(\d{2})", file_name)
        if not match:
            raise HTTPException(status_code=404, detail="无法解析月报文件")

        year = int(match.group(1))
        month = int(match.group(2))

        return await get_monthly_report(year, month)
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"获取最新月报失败: {e}")
        raise HTTPException(status_code=500, detail=f"获取最新月报失败: {str(e)}")


def _extract_report_metadata(content: str, report_type: str, period: str) -> ReportMeta:
    """从报告内容提取元数据"""
    import re

    # 提取基本统计信息
    stock_count = 0
    buy_signals = 0
    hold_signals = 0
    sell_signals = 0

    # 匹配: 周内分析 **12** 只股票 | 🟢买入:0 🟡观望:9 🔴卖出:3
    match = re.search(r"分析\s+\*\*(\d+)\*\*\s+只股票.*?买入:(\d+).*?观望:(\d+).*?卖出:(\d+)", content)
    if match:
        stock_count = int(match.group(1))
        buy_signals = int(match.group(2))
        hold_signals = int(match.group(3))
        sell_signals = int(match.group(4))

    # 提取平均评分: 平均评分: **44.7** / 100
    avg_score = 0.0
    match = re.search(r"平均评分:\s+\*\*([0-9.]+)\*\*\s+/\s+100", content)
    if match:
        avg_score = float(match.group(1))

    # 提取交易日数: 有报告的交易日 | 3 天
    trading_days = 0
    match = re.search(r"有报告的交易日\s+\|\s+(\d+)\s+天", content)
    if match:
        trading_days = int(match.group(1))

    return ReportMeta(
        report_id=f"{report_type}_{period}",
        report_type=report_type,
        period=period,
        generated_at=datetime.now().isoformat(),
        trading_days=trading_days,
        stock_count=stock_count,
        signal_distribution={
            "buy": buy_signals,
            "hold": hold_signals,
            "sell": sell_signals,
        },
        avg_score=avg_score,
        file_path="",
    )


def _extract_period_from_filename(filename: str) -> str:
    """从文件名提取时期信息"""
    import re

    # weekly_report_2026_W45.md -> 2026-W45
    match = re.search(r"weekly_report_(\d{4})_W(\d{2})", filename)
    if match:
        return f"{match.group(1)}-W{match.group(2)}"

    # monthly_report_2026_11.md -> 2026-11
    match = re.search(r"monthly_report_(\d{4})_(\d{2})", filename)
    if match:
        return f"{match.group(1)}-{match.group(2)}"

    return filename
