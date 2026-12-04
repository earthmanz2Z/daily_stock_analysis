#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Kronos预测资源限制器 - 防止撑爆服务器

设计原则：
1. 日报时段（18:00）严格限制：单进程、CPU限制、超时保护
2. 周报/月报（凌晨）可适当放宽
3. 失败不阻断主流程
"""

import os
import psutil
import time
import logging
from datetime import datetime
from typing import Optional

logger = logging.getLogger(__name__)


class ResourceLimiter:
    """资源限制器"""

    def __init__(
        self,
        max_memory_mb: int = 2048,       # 最大内存2GB
        max_cpu_percent: int = 80,       # CPU使用率上限80%
        timeout_seconds: int = 600,      # 超时10分钟
        enable_strict_mode: bool = True  # 严格模式（日报时段）
    ):
        self.max_memory_mb = max_memory_mb
        self.max_cpu_percent = max_cpu_percent
        self.timeout_seconds = timeout_seconds
        self.enable_strict_mode = enable_strict_mode

        self.start_time = None
        self.process = psutil.Process(os.getpid())

    def check_resources(self) -> bool:
        """
        检查资源使用是否超限

        Returns:
            True if OK, False if exceeded limits
        """
        # 检查内存
        mem_info = self.process.memory_info()
        mem_mb = mem_info.rss / 1024 / 1024

        if mem_mb > self.max_memory_mb:
            logger.error(f"❌ Memory limit exceeded: {mem_mb:.1f}MB > {self.max_memory_mb}MB")
            return False

        # 检查CPU（仅在严格模式）
        if self.enable_strict_mode:
            cpu_percent = self.process.cpu_percent(interval=1)
            if cpu_percent > self.max_cpu_percent:
                logger.warning(f"⚠️ CPU usage high: {cpu_percent:.1f}% > {self.max_cpu_percent}%")

        # 检查超时
        if self.start_time:
            elapsed = time.time() - self.start_time
            if elapsed > self.timeout_seconds:
                logger.error(f"❌ Timeout: {elapsed:.1f}s > {self.timeout_seconds}s")
                return False

        return True

    def start_monitoring(self):
        """开始监控"""
        self.start_time = time.time()

        # 设置进程优先级（nice值）
        if self.enable_strict_mode:
            try:
                # nice值 10 = 低优先级，不抢占其他任务
                os.nice(10)
                logger.info("✅ Process priority set to low (nice=10)")
            except:
                pass

    def get_stats(self) -> dict:
        """获取资源统计"""
        mem_info = self.process.memory_info()

        return {
            "memory_mb": mem_info.rss / 1024 / 1024,
            "cpu_percent": self.process.cpu_percent(interval=0.1),
            "elapsed_seconds": time.time() - self.start_time if self.start_time else 0
        }


def is_prime_time() -> bool:
    """
    判断是否为黄金时段（日报生成时间）

    Returns:
        True if 17:00-20:00 Beijing time
    """
    now = datetime.now()
    hour = now.hour

    # 假设服务器时区为UTC+8（北京时间）
    # 17:00-20:00 是日报生成的黄金时段
    return 17 <= hour < 20


def get_resource_limits() -> dict:
    """
    根据时段获取资源限制配置

    Returns:
        {
            "max_memory_mb": int,
            "max_cpu_percent": int,
            "timeout_seconds": int,
            "enable_strict_mode": bool,
            "max_concurrent_stocks": int
        }
    """
    if is_prime_time():
        # 日报时段：严格限制
        return {
            "max_memory_mb": 2048,          # 2GB内存
            "max_cpu_percent": 80,          # CPU 80%
            "timeout_seconds": 600,         # 10分钟超时
            "enable_strict_mode": True,
            "max_concurrent_stocks": 1,     # 串行处理（不并发）
            "sample_count": 50,             # 减少采样（100 → 50）
            "device": "cpu"                 # 强制CPU（不用GPU）
        }
    else:
        # 周报/月报（凌晨）：适当放宽
        return {
            "max_memory_mb": 4096,          # 4GB内存
            "max_cpu_percent": 90,          # CPU 90%
            "timeout_seconds": 1200,        # 20分钟超时
            "enable_strict_mode": False,
            "max_concurrent_stocks": 1,     # 仍串行（安全起见）
            "sample_count": 100,            # 完整采样
            "device": "cpu"                 # CPU优先
        }


# 使用示例（集成到 run_daily_kronos.py）
"""
from src.services.resource_limiter import ResourceLimiter, get_resource_limits

# 获取资源限制配置
limits = get_resource_limits()

# 初始化限制器
limiter = ResourceLimiter(
    max_memory_mb=limits["max_memory_mb"],
    max_cpu_percent=limits["max_cpu_percent"],
    timeout_seconds=limits["timeout_seconds"],
    enable_strict_mode=limits["enable_strict_mode"]
)

# 开始监控
limiter.start_monitoring()

# 运行Kronos
runner = KronosRunner(
    sample_count=limits["sample_count"],
    device=limits["device"]
)

for stock_code, stock_name in TARGET_STOCKS:
    # 检查资源
    if not limiter.check_resources():
        logger.error(f"Resource limit exceeded, skipping {stock_code}")
        break

    # 运行预测
    runner.run_prediction(...)

# 输出统计
stats = limiter.get_stats()
logger.info(f"Resource usage: {stats}")
"""
