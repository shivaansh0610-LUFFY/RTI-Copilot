"""Keeps the last complete read of each PWD Work Report category in the database
(app.models.PwdCategorySnapshot), for app.services.pwd_road_projects.

It is only ever a copy of the live site, never a source of its own: losing it costs one slow
re-read, nothing more. So neither function raises -- a database that is down, not migrated yet,
or not configured at all (DATABASE_URL unset) is logged and treated as "nothing stored", and the
live lookup carries on as it did before this existed.
"""

import logging
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app import db
from app.models import PwdCategorySnapshot

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class StoredCategory:
    fetched_at: datetime  # timezone-aware
    projects: list[dict[str, Any]]


def load(category_id: int) -> StoredCategory | None:
    try:
        with Session(db.get_engine()) as session:
            row = session.scalars(select(PwdCategorySnapshot).where(PwdCategorySnapshot.category_id == category_id)).first()
            if row is None:
                return None
            fetched_at = row.fetched_at
            if fetched_at.tzinfo is None:  # SQLite (the tests) drops the zone; it was stored as UTC
                fetched_at = fetched_at.replace(tzinfo=UTC)
            return StoredCategory(fetched_at=fetched_at, projects=list(row.projects))
    except Exception:
        logger.warning("Could not read the stored PWD category %s", category_id, exc_info=True)
        return None


def save(category_id: int, projects: list[dict[str, Any]], fetched_at: datetime) -> None:
    try:
        with Session(db.get_engine()) as session:
            row = session.scalars(select(PwdCategorySnapshot).where(PwdCategorySnapshot.category_id == category_id)).first()
            if row is None:
                session.add(PwdCategorySnapshot(category_id=category_id, fetched_at=fetched_at, projects=projects))
            else:
                row.fetched_at, row.projects = fetched_at, projects
            session.commit()
    except Exception:
        logger.warning("Could not store the PWD category %s", category_id, exc_info=True)
