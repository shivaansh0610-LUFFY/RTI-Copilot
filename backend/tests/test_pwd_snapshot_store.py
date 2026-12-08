from datetime import UTC, datetime

from app import db
from app.services import pwd_snapshot_store


def test_a_saved_category_loads_back_and_a_second_save_replaces_it(db_engine):
    first = datetime(2026, 12, 8, 5, 0, tzinfo=UTC)
    pwd_snapshot_store.save(2, [{"id": 1, "project_id": "PWD-1", "name": "A"}], first)
    later = datetime(2026, 12, 8, 6, 0, tzinfo=UTC)
    pwd_snapshot_store.save(2, [{"id": 2, "project_id": "PWD-2", "name": "B"}], later)

    stored = pwd_snapshot_store.load(2)

    assert stored is not None
    assert stored.fetched_at == later
    assert stored.projects == [{"id": 2, "project_id": "PWD-2", "name": "B"}]
    assert pwd_snapshot_store.load(56) is None


def test_a_database_that_cannot_be_reached_is_treated_as_nothing_stored(monkeypatch):
    def broken():
        raise RuntimeError("DATABASE_URL is not set")

    monkeypatch.setattr(db, "get_engine", broken)

    assert pwd_snapshot_store.load(2) is None
    pwd_snapshot_store.save(2, [], datetime.now(UTC))  # must not raise
