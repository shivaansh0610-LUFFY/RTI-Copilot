"""Accounts: who is signed in, and the My RTIs list each account keeps.

Every function takes the request's SQLAlchemy session as a keyword argument and commits before it
returns, like app.case_store. Everything here is looked up by the signed-in user's id, so nobody
can read or change another account's entries, whatever key they send.
"""

import hashlib
import json
import re
import secrets
from datetime import UTC, datetime, timedelta
from typing import Any

from pydantic import ValidationError
from sqlalchemy import delete, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models import LoginSession, SavedRti, User
from app.schemas.accounts import SavedRtiData
from app.services.google_identity import GoogleIdentity

SESSION_DAYS = 30
MAX_RTIS = 100  # per account
MAX_RTI_CHARS = 200_000  # of JSON, for one entry with its reply's findings

# PostgreSQL's JSONB cannot hold these (text read from a PDF can have them): a NUL, and half of a
# character that takes two (an emoji cut in the middle).
_UNSTORABLE = re.compile("[\x00\ud800-\udfff]")


def sign_in(identity: GoogleIdentity, *, session: Session) -> tuple[str, User]:
    """The account of this Google identity (made on the first sign-in) and a new session token
    for this browser. Only the token's hash is stored."""
    user = _find_or_create_user(identity, session)
    user.email, user.name = identity.email, identity.name
    now = datetime.now(UTC)
    session.execute(
        delete(LoginSession).where(LoginSession.user_id == user.id, LoginSession.expires_at <= now)
    )
    token = secrets.token_urlsafe(32)
    session.add(
        LoginSession(user_id=user.id, token_hash=_hash(token), expires_at=now + timedelta(days=SESSION_DAYS))
    )
    session.commit()
    return token, user


def user_for_token(token: str, *, session: Session) -> User | None:
    return session.scalar(
        select(User)
        .join(LoginSession, LoginSession.user_id == User.id)
        .where(LoginSession.token_hash == _hash(token), LoginSession.expires_at > datetime.now(UTC))
    )


def sign_out(token: str, *, session: Session) -> None:
    """End this browser's session only; the account's other devices stay signed in."""
    session.execute(delete(LoginSession).where(LoginSession.token_hash == _hash(token)))
    session.commit()


def sync(
    user: User, upserts: list[dict[str, Any]], deletes: list[str], *, session: Session
) -> tuple[list[dict[str, Any]], list[str]]:
    """Apply a browser's changes and return the account's whole list (newest draft first), with
    the keys that could not be saved: not an entry, too large, or over the account's limit.

    When two devices changed the same entry, the later change is kept.
    """
    # One sync of an account at a time, so two devices adding the same entry cannot collide.
    session.execute(select(User.id).where(User.id == user.id).with_for_update())
    if deletes:
        session.execute(delete(SavedRti).where(SavedRti.user_id == user.id, SavedRti.key.in_(deletes)))

    rejected: list[str] = []
    count = session.scalar(select(func.count()).where(SavedRti.user_id == user.id)) or 0
    for item in upserts:
        item = _clean(item)
        entry = _valid(item)
        if entry is None:
            rejected.append(str(item.get("key", ""))[:80])
            continue
        # A device whose clock runs ahead must not win over every later change.
        changed_at = min(entry.updated_at.astimezone(UTC), datetime.now(UTC))
        row = session.scalar(select(SavedRti).where(SavedRti.user_id == user.id, SavedRti.key == entry.key))
        if row is None:
            if count >= MAX_RTIS:
                rejected.append(entry.key)
                continue
            count += 1
            session.add(SavedRti(user_id=user.id, key=entry.key, data=_json(entry), changed_at=changed_at))
            session.flush()  # so the same key later in this list updates the row
        elif changed_at >= _utc(row.changed_at):
            row.data, row.changed_at = _json(entry), changed_at
    session.commit()

    saved = [row.data for row in session.scalars(select(SavedRti).where(SavedRti.user_id == user.id))]
    return sorted(saved, key=lambda data: datetime.fromisoformat(data["createdAt"]), reverse=True), rejected


def _find_or_create_user(identity: GoogleIdentity, session: Session) -> User:
    by_sub = select(User).where(User.google_sub == identity.sub)
    user = session.scalar(by_sub)
    if user is not None:
        return user
    try:
        user = User(google_sub=identity.sub, email=identity.email, name=identity.name)
        session.add(user)
        session.flush()
        return user
    except IntegrityError:
        # Signed in for the first time on two devices at once: the other one made the account.
        session.rollback()
        return session.scalars(by_sub).one()


def _valid(item: dict[str, Any]) -> SavedRtiData | None:
    try:
        entry = SavedRtiData.model_validate(item)
    except ValidationError:
        return None
    size = len(json.dumps(_json(entry), ensure_ascii=False))
    return entry if size <= MAX_RTI_CHARS else None


def _clean(value: Any) -> Any:
    if isinstance(value, str):
        return _UNSTORABLE.sub("", value)
    if isinstance(value, list):
        return [_clean(item) for item in value]
    if isinstance(value, dict):
        return {_clean(key): _clean(item) for key, item in value.items()}
    return value


def _json(entry: SavedRtiData) -> dict[str, Any]:
    return entry.model_dump(mode="json", by_alias=True, exclude_none=True)


def _hash(token: str) -> str:
    # The token is 256 random bits, so a plain hash is enough (there is nothing to guess).
    return hashlib.sha256(token.encode()).hexdigest()


def _utc(moment: datetime) -> datetime:
    # SQLite (the tests) hands back times without their zone; they were stored in UTC.
    return moment.replace(tzinfo=UTC) if moment.tzinfo is None else moment.astimezone(UTC)
