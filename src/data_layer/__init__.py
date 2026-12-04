# -*- coding: utf-8 -*-
"""
Data Layer - SQLite-backed persistence for daily stock analysis

Replaces the runtime/ directory approach with a lightweight, queryable database.
Supports incremental daily updates and pre-computed aggregations.
"""

from .models import DailyOHLCV, TechnicalIndicators, WeeklyAggregate, MonthlyAggregate
from .repository import DataRepository
from .incremental_fetcher import IncrementalDataFetcher
from .migrations import init_database

__all__ = [
    "DailyOHLCV",
    "TechnicalIndicators",
    "WeeklyAggregate",
    "MonthlyAggregate",
    "DataRepository",
    "IncrementalDataFetcher",
    "init_database",
]

