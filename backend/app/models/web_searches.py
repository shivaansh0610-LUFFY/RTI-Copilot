from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy import DateTime, String, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base
from app.models._columns import uuid_pk


class WebSearchCache(Base):
    """The official-site leads one web search found (app.services.web_search), kept for
    web_search.CACHE_DAYS so the same request searched again costs no search credit and answers
    at once. One row per normalised query, replaced when it is searched again after expiring."""

    __tablename__ = "web_search_cache"
    __table_args__ = (UniqueConstraint("query_key", name="uq_web_search_cache_query_key"),)

    id: Mapped[UUID] = uuid_pk()
    # SHA-256 of the normalised query: the lookup key.
    query_key: Mapped[str] = mapped_column(String(64))
    query: Mapped[str] = mapped_column(Text)
    searched_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    # [{"title", "url", "snippet"}, ...]
    leads: Mapped[list[dict[str, Any]]] = mapped_column(JSONB)
