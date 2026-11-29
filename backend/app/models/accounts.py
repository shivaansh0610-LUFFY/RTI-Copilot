from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy import DateTime, ForeignKey, String, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base
from app.models._columns import timestamp, uuid_pk


class User(Base):
    """Someone who signed in with Google. No password is ever seen or stored here."""

    __tablename__ = "users"
    __table_args__ = (UniqueConstraint("google_sub", name="uq_users_google_sub"),)

    id: Mapped[UUID] = uuid_pk()
    # Google's permanent id for the account. The email can change, so it is only for display.
    google_sub: Mapped[str] = mapped_column(String(255))
    email: Mapped[str] = mapped_column(String(320))
    name: Mapped[str] = mapped_column(String(200))
    created_at: Mapped[datetime] = timestamp()


class LoginSession(Base):
    """One signed-in browser. The token itself is only in that browser: this keeps its SHA-256,
    so a leaked copy of the table signs nobody in."""

    __tablename__ = "login_sessions"
    __table_args__ = (UniqueConstraint("token_hash", name="uq_login_sessions_token_hash"),)

    id: Mapped[UUID] = uuid_pk()
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    token_hash: Mapped[str] = mapped_column(String(64))
    created_at: Mapped[datetime] = timestamp()
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class SavedRti(Base):
    """One entry of a user's My RTIs: what the browser keeps for someone not signed in (the
    draft, the filing details, the reply's findings), as app.schemas.accounts.SavedRtiData."""

    __tablename__ = "saved_rtis"
    __table_args__ = (UniqueConstraint("user_id", "key", name="uq_saved_rtis_user_id_key"),)

    id: Mapped[UUID] = uuid_pk()
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    key: Mapped[str] = mapped_column(String(80))
    data: Mapped[dict[str, Any]] = mapped_column(JSONB)
    # When the citizen changed it, by their device's clock: of two devices, the later change wins.
    changed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
