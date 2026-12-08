from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy import DateTime, Integer, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base
from app.models._columns import uuid_pk


class PwdCategorySnapshot(Base):
    """The last complete read of one category of the live PWD Delhi Work Report feed
    (app.services.pwd_road_projects), so a restart does not mean a 15-second re-read, and a day
    the site is down can still be answered from the last copy -- labelled with when it was taken.
    One row per category, replaced whole on every complete read."""

    __tablename__ = "pwd_category_snapshots"
    __table_args__ = (UniqueConstraint("category_id", name="uq_pwd_category_snapshots_category_id"),)

    id: Mapped[UUID] = uuid_pk()
    category_id: Mapped[int] = mapped_column(Integer)
    fetched_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    # [{"id", "project_id", "name", "status", "tender_status"}, ...]
    projects: Mapped[list[dict[str, Any]]] = mapped_column(JSONB)
