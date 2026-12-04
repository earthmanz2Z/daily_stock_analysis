# -*- coding: utf-8 -*-
"""
Report Aggregator - 周报/月报生成引擎

职责：
1. 加载指定日期范围的日报文件
2. 聚合分析数据（信号、评分、股票统计）
3. 生成周报和月报 MD 文件
4. 计算统计指标（平均分、信号分布、高频股票等）
5. 通过邮件发送报告
"""

import os
import re
from datetime import datetime, timedelta, date
from pathlib import Path
from typing import Dict, List, Optional, Tuple, Any
from collections import Counter, defaultdict
import logging

logger = logging.getLogger(__name__)

try:
    from src.config import get_config
    from src.notification_sender.email_sender import EmailSender
except ImportError:
    get_config = None
    EmailSender = None


class ReportAggregator:
    """报告聚合器 - 生成周报和月报"""

    def __init__(self, reports_dir: str = "reports", db_url: str = "sqlite:///market.db"):
        """
        初始化聚合器

        Args:
            reports_dir: 日报文件存储目录
            db_url: SQLite 数据库 URL（新数据层支持）
        """
        self.reports_dir = Path(reports_dir)
        self.reports_dir.mkdir(parents=True, exist_ok=True)

        # 创建周报和月报子目录
        self.weekly_dir = self.reports_dir / "weekly"
        self.monthly_dir = self.reports_dir / "monthly"
        self.weekly_dir.mkdir(exist_ok=True)
        self.monthly_dir.mkdir(exist_ok=True)

        # 初始化新数据层
        self.db_url = db_url
        self.repo = None
        try:
            from src.data_layer import DataRepository
            self.repo = DataRepository(db_url)
            logger.info("SQLite data repository initialized for report aggregator")
        except ImportError:
            logger.warning("SQLite data layer not available; using legacy file-based approach")
        except Exception as e:
            logger.warning("Failed to initialize SQLite data repository: %s", e)

        # 初始化邮件发送器
        self.email_sender = None
        try:
            if get_config is not None and EmailSender is not None:
                config = get_config()
                if getattr(config, "email_sender", None) and getattr(config, "email_password", None):
                    self.email_sender = EmailSender(config)
                    logger.info("Email sender initialized for report aggregator")
        except Exception as e:
            logger.warning("Failed to initialize email sender: %s", e)

    def send_report_by_email(
        self,
        content: str,
        subject: str,
        receivers: Optional[List[str]] = None,
    ) -> bool:
        """
        通过 SMTP 发送报告

        Args:
            content: 报告 Markdown 内容
            subject: 邮件主题
            receivers: 收件人列表（None 则使用配置的默认收件人）

        Returns:
            是否发送成功
        """
        if self.email_sender is None:
            logger.warning("Email sender not configured; skipping email delivery")
            return False
        try:
            result = self.email_sender.send_to_email(
                content=content,
                subject=subject,
                receivers=receivers,
            )
            if result:
                logger.info("Report email sent: %s", subject)
            else:
                logger.warning("Report email send returned False: %s", subject)
            return result
        except Exception as e:
            logger.error("Failed to send report email: %s", e)
            return False

    def _get_weekly_report_data_from_db(self, year: int, week: int) -> Optional[List[Dict[str, Any]]]:
        """
        从 SQLite 数据库中查询周聚合数据（新数据层）

        Args:
            year: 年份
            week: 周数

        Returns:
            周报聚合数据列表，或 None 如果数据库不可用
        """
        if self.repo is None:
            return None

        try:
            from src.data_layer.models import WeeklyAggregate
            session = self.repo.get_session()

            aggregates = session.query(WeeklyAggregate).filter(
                WeeklyAggregate.year == year,
                WeeklyAggregate.week == week
            ).all()
            session.close()

            # 转换为字典列表
            result = []
            for agg in aggregates:
                week_return = (
                    (float(agg.close_price_last) - float(agg.open_price_first)) /
                    float(agg.open_price_first) * 100
                    if agg.open_price_first
                    else 0
                )

                result.append({
                    "stock_id": agg.stock_id,
                    "days_analyzed": agg.days_analyzed,
                    "open_price": float(agg.open_price_first),
                    "close_price": float(agg.close_price_last),
                    "high_price": float(agg.high_price),
                    "low_price": float(agg.low_price),
                    "volume": agg.volume_total,
                    "amount": float(agg.amount_total) if agg.amount_total else 0,
                    "week_return": week_return,
                    "avg_score": float(agg.avg_score) if agg.avg_score else None,
                    "buy_count": agg.buy_count,
                    "hold_count": agg.hold_count,
                    "sell_count": agg.sell_count,
                })

            logger.info(f"从数据库加载周报数据: {year}-W{week:02d}, {len(result)} 只股票")
            return result

        except Exception as e:
            logger.error(f"从数据库查询周报数据失败: {e}")
            return None

    def _get_monthly_report_data_from_db(self, year: int, month: int) -> Optional[List[Dict[str, Any]]]:
        """
        从 SQLite 数据库中查询月聚合数据（新数据层）

        Args:
            year: 年份
            month: 月份

        Returns:
            月报聚合数据列表，或 None 如果数据库不可用
        """
        if self.repo is None:
            return None

        try:
            from src.data_layer.models import MonthlyAggregate
            session = self.repo.get_session()

            aggregates = session.query(MonthlyAggregate).filter(
                MonthlyAggregate.year == year,
                MonthlyAggregate.month == month
            ).all()
            session.close()

            result = []
            for agg in aggregates:
                result.append({
                    "stock_id": agg.stock_id,
                    "days_analyzed": agg.days_analyzed,
                    "open_price": float(agg.open_price_first),
                    "close_price": float(agg.close_price_last),
                    "high_price": float(agg.high_price),
                    "low_price": float(agg.low_price),
                    "volume": agg.volume_total,
                    "amount": float(agg.amount_total) if agg.amount_total else 0,
                    "month_return": float(agg.return_pct) if agg.return_pct else None,
                    "avg_score": float(agg.avg_score) if agg.avg_score else None,
                    "buy_count": agg.buy_count,
                    "hold_count": agg.hold_count,
                    "sell_count": agg.sell_count,
                })

            logger.info(f"从数据库加载月报数据: {year}-{month:02d}, {len(result)} 只股票")
            return result

        except Exception as e:
            logger.error(f"从数据库查询月报数据失败: {e}")
            return None

    def _load_daily_report_data(self, report_path: Path) -> Optional[Dict[str, Any]]:
        """
        从日报 MD 文件中提取数据（遗留方法，向后兼容）

        Args:
            report_path: 日报文件路径

        Returns:
            包含日报数据的字典，或 None 如果解析失败
        """
        try:
            with open(report_path, "r", encoding="utf-8") as f:
                content = f.read()

            data = {
                "date": self._extract_date_from_report(report_path.name),
                "file_path": str(report_path),
                "stocks": [],
                "signals": {"buy": 0, "hold": 0, "sell": 0},
                "scores": [],
                "total_stocks": 0,
            }

            # 提取标题中的统计信息: 共分析 **4** 只股票 | 🟢买入:0 🟡观望:3 🔴卖出:1
            match = re.search(r"共分析\s+\*\*(\d+)\*\*\s+只股票.*?🟢买入:(\d+)\s+🟡观望:(\d+)\s+🔴卖出:(\d+)", content)
            if match:
                data["total_stocks"] = int(match.group(1))
                data["signals"]["buy"] = int(match.group(2))
                data["signals"]["hold"] = int(match.group(3))
                data["signals"]["sell"] = int(match.group(4))

            # 提取每只股票的评分: 评分 51
            score_matches = re.findall(r"\| 评分 (\d+) \|", content)
            data["scores"] = [int(s) for s in score_matches]

            # 提取股票名称和代码: **中国宝安(000009)**
            stock_matches = re.findall(r"\*\*([^*]+\(\d{6,8}\))\*\*", content)
            data["stocks"] = stock_matches[:data["total_stocks"]]  # 仅取分析的股票

            logger.info(f"已加载日报 {report_path.name}: {data['total_stocks']} 只股票, 买入:{data['signals']['buy']}, 观望:{data['signals']['hold']}, 卖出:{data['signals']['sell']}")
            return data

        except Exception as e:
            logger.error(f"解析日报 {report_path} 失败: {e}")
            return None

    def _extract_date_from_report(self, filename: str) -> Optional[date]:
        """从日报文件名提取日期 (report_YYYYMMDD.md)"""
        match = re.match(r"report_(\d{4})(\d{2})(\d{2})", filename)
        if match:
            try:
                return date(int(match.group(1)), int(match.group(2)), int(match.group(3)))
            except ValueError:
                return None
        return None

    def _get_trading_days_in_range(self, start_date: date, end_date: date) -> List[date]:
        """获取日期范围内的交易日（排除周末，粗略估计）"""
        trading_days = []
        current = start_date
        while current <= end_date:
            # 排除周末 (5=Saturday, 6=Sunday)
            if current.weekday() < 5:
                trading_days.append(current)
            current += timedelta(days=1)
        return trading_days

    def _get_reports_in_range(self, start_date: date, end_date: date) -> List[Tuple[date, Path]]:
        """获取日期范围内存在的日报文件"""
        reports = []
        for report_file in sorted(self.reports_dir.glob("report_*.md")):
            report_date = self._extract_date_from_report(report_file.name)
            if report_date and start_date <= report_date <= end_date:
                reports.append((report_date, report_file))
        return reports

    def _generate_weekly_markdown_from_db(self, year: int, week: int, db_data: List[Dict[str, Any]]) -> str:
        """
        从数据库数据生成周报 Markdown（新数据层）

        Args:
            year: 年份
            week: 周数
            db_data: 数据库查询的周聚合数据列表

        Returns:
            周报 Markdown 内容
        """
        if not db_data:
            return ""

        # 计算统计数据
        total_stocks = len(db_data)
        total_buy = sum(agg["buy_count"] for agg in db_data)
        total_hold = sum(agg["hold_count"] for agg in db_data)
        total_sell = sum(agg["sell_count"] for agg in db_data)
        avg_score = sum(agg["avg_score"] for agg in db_data if agg["avg_score"]) / len([a for a in db_data if a["avg_score"]]) if any(a["avg_score"] for a in db_data) else 0

        total_signals = total_buy + total_hold + total_sell
        buy_pct = (total_buy / total_signals * 100) if total_signals > 0 else 0
        hold_pct = (total_hold / total_signals * 100) if total_signals > 0 else 0
        sell_pct = (total_sell / total_signals * 100) if total_signals > 0 else 0

        # 计算周期
        jan_4 = date(year, 1, 4)
        week_1_monday = jan_4 - timedelta(days=jan_4.weekday())
        week_start = week_1_monday + timedelta(weeks=week - 1)
        week_end = week_start + timedelta(days=6)

        # 构建 MD 内容
        md = f"""# 📅 {year}年 第{week}周 周报

**周期**: {week_start} ～ {week_end}

> 周内分析 **{total_stocks}** 只股票 |
> 🟢买入:{total_buy} 🟡观望:{total_hold} 🔴卖出:{total_sell} |
> 📊 平均评分: **{avg_score:.1f}** / 100

## 📊 周内统计

| 指标 | 数值 |
|-----|------|
| 周内分析股票数 | {total_stocks} 只 |
| 买入信号 | {total_buy} ({buy_pct:.1f}%) |
| 持有信号 | {total_hold} ({hold_pct:.1f}%) |
| 卖出信号 | {total_sell} ({sell_pct:.1f}%) |
| 平均评分 | {avg_score:.1f} / 100 |
| 最高价格 | {max(agg['high_price'] for agg in db_data):.2f} |
| 最低价格 | {min(agg['low_price'] for agg in db_data):.2f} |

## 🎯 周内关注（按平均评分排序）

"""
        # 按评分排序并显示前 10 只
        sorted_data = sorted(db_data, key=lambda x: x["avg_score"] or 0, reverse=True)
        for agg in sorted_data[:10]:
            md += f"- **{agg['stock_id']}**: 评分 {agg['avg_score']:.0f} | 信号: 🟢{agg['buy_count']} 🟡{agg['hold_count']} 🔴{agg['sell_count']}\n"

        md += f"""
---

> **数据来源**: SQLite 数据层自动聚合
> **生成时间**: {datetime.now().strftime("%Y-%m-%d %H:%M:%S")}
> **周报类型**: 自动生成汇总（数据库版）
"""
        return md

    def generate_weekly_report(self, year: int, week: int) -> Optional[str]:
        """
        生成周报

        Args:
            year: 年份
            week: 周数 (1-52)

        Returns:
            生成的周报文件路径，或 None 如果生成失败
        """
        try:
            # 计算周的起始日期和结束日期
            jan_4 = date(year, 1, 4)
            week_1_monday = jan_4 - timedelta(days=jan_4.weekday())
            week_start = week_1_monday + timedelta(weeks=week - 1)
            week_end = week_start + timedelta(days=6)

            logger.info(f"生成周报: {year}年第{week}周 ({week_start} ~ {week_end})")

            md_content = None

            # ✨ 优先尝试从数据库查询（新数据层）
            if self.repo is not None:
                db_data = self._get_weekly_report_data_from_db(year, week)
                if db_data and len(db_data) > 0:
                    md_content = self._generate_weekly_markdown_from_db(year, week, db_data)
                    logger.info(f"周报从数据库生成: {len(db_data)} 只股票")

            # 回退到文件解析（向后兼容）
            if md_content is None:
                reports_data = []
                for report_date, report_path in self._get_reports_in_range(week_start, week_end):
                    data = self._load_daily_report_data(report_path)
                    if data:
                        reports_data.append(data)

                if not reports_data:
                    logger.warning(f"周报 {year}年第{week}周: 未找到日报数据")
                    return None

                # 聚合数据
                stats = self._aggregate_report_data(reports_data)
                stats["period_type"] = "weekly"
                stats["year"] = year
                stats["week"] = week
                stats["start_date"] = week_start
                stats["end_date"] = week_end

                # 生成 MD 文件
                md_content = self._generate_weekly_markdown(stats, reports_data)
                logger.info(f"周报从文件生成: {len(reports_data)} 天日报")

            # 保存文件
            output_file = self.weekly_dir / f"weekly_report_{year}_W{week:02d}.md"
            with open(output_file, "w", encoding="utf-8") as f:
                f.write(md_content)

            logger.info(f"周报已生成: {output_file}")

            # 发送邮件
            subject = f"📅 周报 - {year}年 第{week:02d}周"
            self.send_report_by_email(md_content, subject)

            return str(output_file)

        except Exception as e:
            logger.error(f"生成周报失败: {e}", exc_info=True)
            return None

    def _generate_monthly_markdown_from_db(self, year: int, month: int, db_data: List[Dict[str, Any]]) -> str:
        """
        从数据库数据生成月报 Markdown（新数据层）

        Args:
            year: 年份
            month: 月份
            db_data: 数据库查询的月聚合数据列表

        Returns:
            月报 Markdown 内容
        """
        if not db_data:
            return ""

        # 计算统计数据
        total_stocks = len(db_data)
        total_buy = sum(agg["buy_count"] for agg in db_data)
        total_hold = sum(agg["hold_count"] for agg in db_data)
        total_sell = sum(agg["sell_count"] for agg in db_data)
        avg_score = sum(agg["avg_score"] for agg in db_data if agg["avg_score"]) / len([a for a in db_data if a["avg_score"]]) if any(a["avg_score"] for a in db_data) else 0

        total_signals = total_buy + total_hold + total_sell
        buy_pct = (total_buy / total_signals * 100) if total_signals > 0 else 0
        hold_pct = (total_hold / total_signals * 100) if total_signals > 0 else 0
        sell_pct = (total_sell / total_signals * 100) if total_signals > 0 else 0

        # 计算月期
        if month == 12:
            month_end = date(year + 1, 1, 1) - timedelta(days=1)
        else:
            month_end = date(year, month + 1, 1) - timedelta(days=1)
        month_start = date(year, month, 1)

        # 评分分布
        score_distribution = {
            "90-100": 0, "80-89": 0, "70-79": 0, "60-69": 0, "<60": 0
        }
        for agg in db_data:
            score = agg.get("avg_score") or 0
            if score >= 90:
                score_distribution["90-100"] += 1
            elif score >= 80:
                score_distribution["80-89"] += 1
            elif score >= 70:
                score_distribution["70-79"] += 1
            elif score >= 60:
                score_distribution["60-69"] += 1
            else:
                score_distribution["<60"] += 1

        # 构建 MD 内容
        md = f"""# 📆 {year}-{month:02d} 月报

**周期**: {month_start.strftime("%Y-%m-%d")} ～ {month_end.strftime("%Y-%m-%d")}

> 月内分析 **{total_stocks}** 只股票 |
> 🟢买入:{total_buy} 🟡观望:{total_hold} 🔴卖出:{total_sell} |
> 📊 平均评分: **{avg_score:.1f}** / 100

## 📊 月度统计

| 指标 | 数值 | 占比 |
|-----|------|------|
| 月内分析股票数 | {total_stocks} 只 | - |
| 买入信号 | {total_buy} | {buy_pct:.1f}% |
| 持有信号 | {total_hold} | {hold_pct:.1f}% |
| 卖出信号 | {total_sell} | {sell_pct:.1f}% |
| 平均评分 | {avg_score:.1f} / 100 | - |

## 📈 月内表现分布

**评分分布**:

| 评分范围 | 股票数 | 占比 |
|---------|--------|------|
| 90-100分 | {score_distribution["90-100"]} | {score_distribution["90-100"] / total_stocks * 100:.1f}% |
| 80-89分 | {score_distribution["80-89"]} | {score_distribution["80-89"] / total_stocks * 100:.1f}% |
| 70-79分 | {score_distribution["70-79"]} | {score_distribution["70-79"] / total_stocks * 100:.1f}% |
| 60-69分 | {score_distribution["60-69"]} | {score_distribution["60-69"] / total_stocks * 100:.1f}% |
| <60分 | {score_distribution["<60"]} | {score_distribution["<60"] / total_stocks * 100:.1f}% |

## 🎯 月内关注（按平均评分排序）

"""
        # 按评分排序并显示前 15 只
        sorted_data = sorted(db_data, key=lambda x: x["avg_score"] or 0, reverse=True)
        for agg in sorted_data[:15]:
            md += f"- **{agg['stock_id']}**: 评分 {agg['avg_score']:.0f} | 信号: 🟢{agg['buy_count']} 🟡{agg['hold_count']} 🔴{agg['sell_count']}\n"

        md += f"""
---

> **数据来源**: SQLite 数据层自动聚合
> **生成时间**: {datetime.now().strftime("%Y-%m-%d %H:%M:%S")}
> **月报类型**: 自动生成汇总（数据库版）
"""
        return md

    def generate_monthly_report(self, year: int, month: int) -> Optional[str]:
        """
        生成月报

        Args:
            year: 年份
            month: 月份 (1-12)

        Returns:
            生成的月报文件路径，或 None 如果生成失败
        """
        try:
            # 计算月的起始和结束日期
            if month == 12:
                month_end = date(year + 1, 1, 1) - timedelta(days=1)
            else:
                month_end = date(year, month + 1, 1) - timedelta(days=1)
            month_start = date(year, month, 1)

            logger.info(f"生成月报: {year}年{month}月 ({month_start} ~ {month_end})")

            md_content = None

            # ✨ 优先尝试从数据库查询（新数据层）
            if self.repo is not None:
                db_data = self._get_monthly_report_data_from_db(year, month)
                if db_data and len(db_data) > 0:
                    md_content = self._generate_monthly_markdown_from_db(year, month, db_data)
                    logger.info(f"月报从数据库生成: {len(db_data)} 只股票")

            # 回退到文件解析（向后兼容）
            if md_content is None:
                reports_data = []
                for report_date, report_path in self._get_reports_in_range(month_start, month_end):
                    data = self._load_daily_report_data(report_path)
                    if data:
                        reports_data.append(data)

                if not reports_data:
                    logger.warning(f"月报 {year}年{month}月: 未找到日报数据")
                    return None

                # 聚合数据
                stats = self._aggregate_report_data(reports_data)
                stats["period_type"] = "monthly"
                stats["year"] = year
                stats["month"] = month
                stats["start_date"] = month_start
                stats["end_date"] = month_end

                # 生成 MD 文件
                md_content = self._generate_monthly_markdown(stats, reports_data)
                logger.info(f"月报从文件生成: {len(reports_data)} 天日报")

            # 保存文件
            output_file = self.monthly_dir / f"monthly_report_{year}_{month:02d}.md"
            with open(output_file, "w", encoding="utf-8") as f:
                f.write(md_content)

            logger.info(f"月报已生成: {output_file}")

            # 发送邮件
            subject = f"📊 月报 - {year}年 {month}月"
            self.send_report_by_email(md_content, subject)

            return str(output_file)

        except Exception as e:
            logger.error(f"生成月报失败: {e}", exc_info=True)
            return None

    def _aggregate_report_data(self, reports_data: List[Dict[str, Any]]) -> Dict[str, Any]:
        """聚合多个日报的数据"""

        aggregated = {
            "total_reports": len(reports_data),
            "total_stocks_analyzed": 0,
            "total_buy_signals": 0,
            "total_hold_signals": 0,
            "total_sell_signals": 0,
            "all_scores": [],
            "stock_frequency": Counter(),
            "avg_score": 0.0,
        }

        for report in reports_data:
            aggregated["total_stocks_analyzed"] += report["total_stocks"]
            aggregated["total_buy_signals"] += report["signals"]["buy"]
            aggregated["total_hold_signals"] += report["signals"]["hold"]
            aggregated["total_sell_signals"] += report["signals"]["sell"]
            aggregated["all_scores"].extend(report["scores"])

            # 统计股票频率
            for stock in report["stocks"]:
                aggregated["stock_frequency"][stock] += 1

        # 计算平均评分
        if aggregated["all_scores"]:
            aggregated["avg_score"] = sum(aggregated["all_scores"]) / len(aggregated["all_scores"])

        # 获取高频股票 (出现3次或以上)
        aggregated["high_frequency_stocks"] = [
            (stock, count) for stock, count in aggregated["stock_frequency"].most_common()
            if count >= 3
        ]

        return aggregated

    def _generate_weekly_markdown(self, stats: Dict[str, Any], reports_data: List[Dict[str, Any]]) -> str:
        """生成周报 Markdown 内容"""

        year = stats["year"]
        week = stats["week"]
        start_date = stats["start_date"]
        end_date = stats["end_date"]

        # 计算比例
        total = stats["total_buy_signals"] + stats["total_hold_signals"] + stats["total_sell_signals"]
        buy_pct = (stats["total_buy_signals"] / total * 100) if total > 0 else 0
        hold_pct = (stats["total_hold_signals"] / total * 100) if total > 0 else 0
        sell_pct = (stats["total_sell_signals"] / total * 100) if total > 0 else 0

        # 构建 MD 内容
        md = f"""# 📅 {year}年 第{week}周 周报

**周期**: {start_date} ～ {end_date}

> 周内分析 **{stats["total_stocks_analyzed"]}** 只股票 |
> 🟢买入:{stats["total_buy_signals"]} 🟡观望:{stats["total_hold_signals"]} 🔴卖出:{stats["total_sell_signals"]} |
> 📊 平均评分: **{stats["avg_score"]:.1f}** / 100

## 📊 周内统计

| 指标 | 数值 |
|-----|------|
| 有报告的交易日 | {stats["total_reports"]} 天 |
| 周内分析股票数 | {stats["total_stocks_analyzed"]} 只 |
| 日均分析 | {stats["total_stocks_analyzed"] / stats["total_reports"]:.1f} 只 |
| 买入信号 | {stats["total_buy_signals"]} ({buy_pct:.1f}%) |
| 持有信号 | {stats["total_hold_signals"]} ({hold_pct:.1f}%) |
| 卖出信号 | {stats["total_sell_signals"]} ({sell_pct:.1f}%) |
| 平均评分 | {stats["avg_score"]:.1f} / 100 |

## 🎯 重点关注（本周高频股票）

"""

        for stock, count in stats["high_frequency_stocks"][:5]:
            # 获取该股票的平均评分
            stock_scores = []
            for report in reports_data:
                for i, s in enumerate(report["stocks"]):
                    if s == stock and i < len(report["scores"]):
                        stock_scores.append(report["scores"][i])

            avg_score = sum(stock_scores) / len(stock_scores) if stock_scores else 0
            md += f"- **{stock}**: {count}次出现 | 均评分 {avg_score:.0f} | 信号: 观望\n"

        # 添加日报快速查询表
        md += "\n## 📋 日报快速查询\n\n"
        md += "| 日期 | 分析数 | 买入 | 持有 | 卖出 | 报告 |\n"
        md += "|------|-------|------|------|------|------|\n"

        for report in sorted(reports_data, key=lambda x: x["date"]):
            date_str = report["date"].strftime("%m-%d")
            weekday = ["周一", "周二", "周三", "周四", "周五", "周六", "周日"][report["date"].weekday()]
            report_name = f"report_{report['date'].strftime('%Y%m%d')}.md"
            md += f"| {date_str} {weekday} | {report['total_stocks']} | {report['signals']['buy']} | {report['signals']['hold']} | {report['signals']['sell']} | [查看](../reports/{report_name}) |\n"

        md += f"""
---

> **数据来源**: 本周日报自动聚合
> **生成时间**: {datetime.now().strftime("%Y-%m-%d %H:%M:%S")}
> **周报类型**: 自动生成汇总
"""

        return md

    def _generate_monthly_markdown(self, stats: Dict[str, Any], reports_data: List[Dict[str, Any]]) -> str:
        """生成月报 Markdown 内容"""

        year = stats["year"]
        month = stats["month"]

        # 计算比例
        total = stats["total_buy_signals"] + stats["total_hold_signals"] + stats["total_sell_signals"]
        buy_pct = (stats["total_buy_signals"] / total * 100) if total > 0 else 0
        hold_pct = (stats["total_hold_signals"] / total * 100) if total > 0 else 0
        sell_pct = (stats["total_sell_signals"] / total * 100) if total > 0 else 0

        # 计算评分分布
        score_distribution = {
            "90-100": 0, "80-89": 0, "70-79": 0, "60-69": 0, "<60": 0
        }
        for score in stats["all_scores"]:
            if score >= 90:
                score_distribution["90-100"] += 1
            elif score >= 80:
                score_distribution["80-89"] += 1
            elif score >= 70:
                score_distribution["70-79"] += 1
            elif score >= 60:
                score_distribution["60-69"] += 1
            else:
                score_distribution["<60"] += 1

        md = f"""# 📆 {year}-{month:02d} 月报

**周期**: {stats["start_date"].strftime("%Y-%m-%d")} ～ {stats["end_date"].strftime("%Y-%m-%d")}

> 月内分析 **{stats["total_stocks_analyzed"]}** 只股票 |
> 🟢买入:{stats["total_buy_signals"]} 🟡观望:{stats["total_hold_signals"]} 🔴卖出:{stats["total_sell_signals"]} |
> 📊 平均评分: **{stats["avg_score"]:.1f}** / 100

## 📊 月度统计

| 指标 | 数值 | 占比 |
|-----|------|------|
| 有报告的交易日 | {stats["total_reports"]} 天 | - |
| 月内分析股票数 | {stats["total_stocks_analyzed"]} 只 | - |
| 日均分析 | {stats["total_stocks_analyzed"] / stats["total_reports"]:.1f} 只 | - |
| 买入信号 | {stats["total_buy_signals"]} | {buy_pct:.1f}% |
| 持有信号 | {stats["total_hold_signals"]} | {hold_pct:.1f}% |
| 卖出信号 | {stats["total_sell_signals"]} | {sell_pct:.1f}% |
| 平均评分 | {stats["avg_score"]:.1f} / 100 | - |

## 📈 月内表现分布

**评分分布（按平均分）**:

| 评分范围 | 股票数 | 占比 |
|---------|--------|------|
| 90-100分 | {score_distribution["90-100"]} | {score_distribution["90-100"] / len(stats["all_scores"]) * 100:.1f}% |
| 80-89分 | {score_distribution["80-89"]} | {score_distribution["80-89"] / len(stats["all_scores"]) * 100:.1f}% |
| 70-79分 | {score_distribution["70-79"]} | {score_distribution["70-79"] / len(stats["all_scores"]) * 100:.1f}% |
| 60-69分 | {score_distribution["60-69"]} | {score_distribution["60-69"] / len(stats["all_scores"]) * 100:.1f}% |
| <60分 | {score_distribution["<60"]} | {score_distribution["<60"] / len(stats["all_scores"]) * 100:.1f}% |

## 🎯 高频关注（月内高频股票）

"""

        for stock, count in stats["high_frequency_stocks"][:8]:
            # 获取该股票的平均评分
            stock_scores = []
            for report in reports_data:
                for i, s in enumerate(report["stocks"]):
                    if s == stock and i < len(report["scores"]):
                        stock_scores.append(report["scores"][i])

            avg_score = sum(stock_scores) / len(stock_scores) if stock_scores else 0
            md += f"- **{stock}**: {count}次 | 评分 {avg_score:.0f} | 信号: 观望\n"

        md += f"""
## 📊 操作信号分析

**月内最常见的操作建议**:

- 观望: {stats["total_hold_signals"]}次 ({hold_pct:.1f}%)
"""

        # 如果有买入或卖出信号，也显示
        if stats["total_buy_signals"] > 0:
            md += f"- 买入: {stats['total_buy_signals']}次 ({buy_pct:.1f}%)\n"
        if stats["total_sell_signals"] > 0:
            md += f"- 卖出: {stats['total_sell_signals']}次 ({sell_pct:.1f}%)\n"

        # 计算周分布
        from collections import defaultdict
        weekly_distribution = defaultdict(lambda: {"stocks": 0, "buy": 0, "hold": 0, "sell": 0})
        for report in reports_data:
            # 计算周数
            week_num = report["date"].isocalendar()[1]
            weekly_distribution[week_num]["stocks"] += report["total_stocks"]
            weekly_distribution[week_num]["buy"] += report["signals"]["buy"]
            weekly_distribution[week_num]["hold"] += report["signals"]["hold"]
            weekly_distribution[week_num]["sell"] += report["signals"]["sell"]

        md += "\n## 📋 周内分布\n\n"
        md += "| 周 | 交易日 | 分析数 | 买入 | 持有 | 卖出 | 平均分 |\n"
        md += "|-----|-------|--------|------|------|------|--------|\n"

        for week_num in sorted(weekly_distribution.keys()):
            week_data = weekly_distribution[week_num]
            # 计算该周的平均分
            week_scores = []
            for report in reports_data:
                if report["date"].isocalendar()[1] == week_num:
                    week_scores.extend(report["scores"])
            week_avg_score = sum(week_scores) / len(week_scores) if week_scores else 0

            # 统计该周的交易日数
            trading_days = len([r for r in reports_data if r["date"].isocalendar()[1] == week_num])

            md += f"| W{week_num} | {trading_days} | {week_data['stocks']} | {week_data['buy']} | {week_data['hold']} | {week_data['sell']} | {week_avg_score:.0f} |\n"

        md += f"""

---

> **数据来源**: 本月日报自动聚合
> **生成时间**: {datetime.now().strftime("%Y-%m-%d %H:%M:%S")}
> **月报类型**: 自动生成汇总
> **交易日覆盖**: {stats["total_reports"]}天 / 约{stats["total_reports"]}个交易日
"""

        return md
