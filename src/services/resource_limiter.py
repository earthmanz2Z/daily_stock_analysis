#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Kronos预测资源限制器 - 凌晨2点固定运行，宽松限制

修正后的策略：
- Kronos预测固定在凌晨2点运行（非黄金时段）
- 始终使用100次完整采样
- 宽松的资源限制（4GB内存，90% CPU，30分钟超时）
"""

import os
import psutil
import time
import logging
from datetime import datetime
from typing import Optional

logger = logging.getLogger(__name__)


class ResourceLimiter:
    """资源限制器 - 简化版，凌晨运行固定配置"""

    def __init__(
        self,
        max_memory_mb: int = 4096,       # 凌晨固定4GB
        max_cpu_percent: int = 90,       # CPU上限90%
        timeout_seconds: int = 1800,     # 凌晨固定30分钟
        enable_strict_mode: bool = False # 凌晨不启用严格模式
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
        logger.info(f"✅ Resource limiter started: max_memory={self.max_memory_mb}MB, timeout={self.timeout_seconds}s")

    def get_stats(self) -> dict:
        """获取资源统计"""
        mem_info = self.process.memory_info()

        return {
            "memory_mb": mem_info.rss / 1024 / 1024,
            "cpu_percent": self.process.cpu_percent(interval=0.1),
            "elapsed_seconds": time.time() - self.start_time if self.start_time else 0
        }


def get_resource_limits() -> dict:
    """
    获取资源限制配置（凌晨2点固定配置）

    Kronos预测固定在凌晨2点运行，始终使用完整采样和宽松限制

    Returns:
        {
            "max_memory_mb": 4096,
            "max_cpu_percent": 90,
            "timeout_seconds": 1800,  # 30分钟
            "enable_strict_mode": False,
            "max_concurrent_stocks": 1,
            "sample_count": 100,  # 完整采样
            "device": "cpu"
        }
    """
    return {
        "max_memory_mb": 4096,          # 4GB内存
        "max_cpu_percent": 90,          # CPU 90%
        "timeout_seconds": 1800,        # 30分钟超时（4只股票 × 100采样）
        "enable_strict_mode": False,    # 凌晨不启用严格模式
        "max_concurrent_stocks": 1,     # 串行处理
        "sample_count": 100,            # 完整采样（日数据需要100条预测路径）
        "device": "cpu"                 # CPU优先
    }
