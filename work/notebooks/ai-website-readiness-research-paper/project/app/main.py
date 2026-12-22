"""Phase 1 architecture verification entrypoint."""

from __future__ import annotations

import json
from dataclasses import asdict

from app.config import load_settings
from app.core.logging_config import configure_logging
from app.database.db_manager import DatabaseManager


def inspect_architecture() -> dict:
    """Load validated settings, initialize database, and return system blueprint summary."""
    settings = load_settings()
    logger = configure_logging(level=settings.log_level)
    logger.info("Initialized configuration for %s (%s)", settings.project_name, settings.version)

    db = DatabaseManager(
        db_path=settings.database.sqlite_path,
        enable_foreign_keys=settings.database.enable_foreign_keys,
    )
    db.initialize_database()
    tables = db.list_tables()
    logger.info("Verified SQLite schema with %d tables", len(tables))

    return {
        "project_name": settings.project_name,
        "version": settings.version,
        "ai_crawler_agents": settings.ai_crawler_agents,
        "scoring_weights": settings.scoring_weights.as_dict(),
        "scoring_weights_total": settings.scoring_weights.total,
        "database_tables": tables,
    }


if __name__ == "__main__":
    summary = inspect_architecture()
    print(json.dumps(summary, indent=2))
