# -*- coding: utf-8 -*-
"""
Database migrations and initialization

Provides CLI commands for schema setup and verification.
"""

import logging
from pathlib import Path

from .models import Base
from .repository import DataRepository

logger = logging.getLogger(__name__)


def init_database(db_url: str = "sqlite:///market.db") -> DataRepository:
    """
    Initialize database with all required tables

    Args:
        db_url: SQLAlchemy connection string

    Returns:
        DataRepository instance
    """
    repo = DataRepository(db_url)
    logger.info(f"Database initialized successfully: {db_url}")
    return repo


def verify_database(db_url: str = "sqlite:///market.db") -> bool:
    """
    Verify database schema and connectivity

    Args:
        db_url: SQLAlchemy connection string

    Returns:
        True if database is healthy
    """
    try:
        repo = DataRepository(db_url)

        # Test query
        session = repo.get_session()
        session.execute("SELECT 1")
        session.close()

        logger.info("Database verification successful")
        return True
    except Exception as e:
        logger.error(f"Database verification failed: {e}")
        return False


if __name__ == "__main__":
    import sys

    if len(sys.argv) > 1 and sys.argv[1] == "verify":
        db_path = sys.argv[2] if len(sys.argv) > 2 else "sqlite:///market.db"
        verify_database(db_path)
    else:
        db_path = sys.argv[1] if len(sys.argv) > 1 else "sqlite:///market.db"
        init_database(db_path)
