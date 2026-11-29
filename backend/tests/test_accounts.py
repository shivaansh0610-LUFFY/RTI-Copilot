import json
import time
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import httpx
import jwt
import pytest
from corpus_support import database_session
from cryptography.hazmat.primitives.asymmetric import rsa
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import account_store
from app.config import get_settings
from app.models import LoginSession, SavedRti, User
from app.services import google_identity
from app.services.google_identity import GoogleIdentity

CLIENT_ID = "test-client.apps.googleusercontent.com"
GOOGLE_KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)
OTHER_KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)


def jwks(*keys: tuple[str, rsa.RSAPrivateKey]) -> dict:
    return {
        "keys": [
            {**jwt.algorithms.RSAAlgorithm.to_jwk(key.public_key(), as_dict=True), "kid": kid, "alg": "RS256", "use": "sig"}
            for kid, key in keys
        ]
    }


def credential(key=GOOGLE_KEY, kid="google-1", algorithm="RS256", **claims) -> str:
    now = int(time.time())
    payload = {
        "iss": "https://accounts.google.com",
        "aud": CLIENT_ID,
        "sub": "1001",
        "email": "asha@example.com",
        "name": "Asha Verma",
        "iat": now,
        "exp": now + 3600,
    } | claims
    return jwt.encode(
        {name: value for name, value in payload.items() if value is not None}, key, algorithm=algorithm, headers={"kid": kid}
    )


@pytest.fixture(autouse=True)
def google(monkeypatch):
    """Google's key server, without Google: counts the fetches and can be taken down."""
    state = {"fetches": 0, "down": False, "jwks": jwks(("google-1", GOOGLE_KEY))}

    def get(url, timeout):
        assert url == google_identity.KEYS_URL
        state["fetches"] += 1
        if state["down"]:
            raise httpx.ConnectError("down")
        return httpx.Response(200, json=state["jwks"], request=httpx.Request("GET", url))

    monkeypatch.setattr(google_identity.httpx, "get", get)
    monkeypatch.setattr(google_identity, "_keys", {})
    monkeypatch.setattr(google_identity, "_fetched_at", None)
    monkeypatch.setattr(get_settings(), "google_client_id", CLIENT_ID)
    return state


def sign_in(client, **claims) -> str:
    response = client.post("/auth/google", json={"credential": credential(**claims)})
    assert response.status_code == 200, response.text
    return response.json()["token"]


def bearer(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def rti(key="case-1", updated="2026-11-20T10:00:00.000Z", **fields) -> dict:
    return {
        "key": key,
        "caseId": key,
        "title": "Pothole on Ring Road",
        "createdAt": "2026-11-20T09:00:00.000Z",
        "updatedAt": updated,
        "requests": [
            {
                "id": "RQ-001",
                "category": "Work order",
                "title": "Copy of the work order",
                "authority": "PWD",
                "period": "Last 1 year",
                "quality": "good",
            }
        ],
        "draftText": "To the PIO ...",
    } | fields


def sync(client, token, upserts=(), deletes=()) -> dict:
    response = client.post(
        "/account/rtis/sync", json={"upserts": list(upserts), "deletes": list(deletes)}, headers=bearer(token)
    )
    assert response.status_code == 200, response.text
    return response.json()


# --- signing in ---------------------------------------------------------------------------------


def test_a_google_credential_signs_in_and_the_token_is_stored_only_as_a_hash(client, db_engine):
    response = client.post("/auth/google", json={"credential": credential()})

    body = response.json()
    assert response.status_code == 200
    assert body["account"] == {"name": "Asha Verma", "email": "asha@example.com"}
    with Session(db_engine) as session:
        stored = session.scalars(select(LoginSession)).one()
        assert body["token"] not in (stored.token_hash, str(stored.id))
        assert len(stored.token_hash) == 64
        assert session.scalars(select(User)).one().google_sub == "1001"


def test_signing_in_again_is_the_same_account_even_if_the_email_changed(client, db_engine):
    first = sign_in(client)
    sync(client, first, [rti()])
    second = sign_in(client, email="asha.new@example.com", name="Asha V")

    assert [entry["key"] for entry in sync(client, second)["rtis"]] == ["case-1"]
    with Session(db_engine) as session:
        user = session.scalars(select(User)).one()
        assert (user.email, user.name) == ("asha.new@example.com", "Asha V")


@pytest.mark.parametrize(
    "bad",
    [
        lambda: credential(key=OTHER_KEY),  # signed by someone else
        lambda: credential(aud="another-site.apps.googleusercontent.com"),  # made for another site
        lambda: credential(iss="https://evil.example"),
        lambda: credential(exp=int(time.time()) - 3600),
        lambda: credential(iat=int(time.time()) + 3600),
        lambda: credential(sub=None),
        lambda: credential(email=None),
        lambda: credential(exp=None),
        lambda: credential(kid="unknown"),
        lambda: credential(key="x" * 64, algorithm="HS256"),
        lambda: jwt.encode({"sub": "1001"}, None, algorithm="none", headers={"kid": "google-1"}),
        lambda: "not-a-token",
    ],
)
def test_anything_google_did_not_sign_for_this_site_is_refused(client, db_engine, bad):
    response = client.post("/auth/google", json={"credential": bad()})

    assert response.status_code == 401
    with Session(db_engine) as session:
        assert session.scalars(select(User)).all() == []


def test_without_a_client_id_signing_in_is_off(client, monkeypatch):
    monkeypatch.setattr(get_settings(), "google_client_id", "")

    assert client.post("/auth/google", json={"credential": credential()}).status_code == 501


def test_google_being_unreachable_is_said_and_is_not_a_bad_credential(client, google):
    google["down"] = True

    response = client.post("/auth/google", json={"credential": credential()})

    assert response.status_code == 500
    assert "Google could not be reached" in response.json()["detail"]


def test_googles_keys_are_kept_and_made_up_key_ids_do_not_refetch_them(client, google):
    sign_in(client)
    sign_in(client)
    for n in range(5):
        client.post("/auth/google", json={"credential": credential(kid=f"made-up-{n}")})

    assert google["fetches"] == 1


def test_a_rotated_google_key_is_fetched(client, google, monkeypatch):
    sign_in(client)
    google["jwks"] = jwks(("google-2", OTHER_KEY))
    monkeypatch.setattr(google_identity, "_fetched_at", time.monotonic() - google_identity.REFETCH_SECONDS - 1)

    sign_in(client, key=OTHER_KEY, kid="google-2")

    assert google["fetches"] == 2


def test_a_name_is_made_from_the_email_when_google_gives_none(client):
    response = client.post("/auth/google", json={"credential": credential(name=None)})

    assert response.json()["account"]["name"] == "asha"


# --- sessions -----------------------------------------------------------------------------------


@pytest.mark.parametrize("headers", [{}, {"Authorization": "Bearer nonsense"}, {"Authorization": "Basic abc"}])
def test_the_list_needs_a_session(client, headers):
    response = client.post("/account/rtis/sync", json={}, headers=headers)

    assert response.status_code == 401


def test_signing_out_ends_this_browser_only(client):
    laptop, phone = sign_in(client), sign_in(client)

    assert client.post("/auth/sign-out", headers=bearer(laptop)).status_code == 204

    assert client.post("/account/rtis/sync", json={}, headers=bearer(laptop)).status_code == 401
    assert sync(client, phone) == {"rtis": [], "rejected": []}


def test_signing_out_twice_or_without_a_token_is_harmless(client):
    assert client.post("/auth/sign-out").status_code == 204
    assert client.post("/auth/sign-out", headers=bearer("gone")).status_code == 204


def test_an_expired_session_no_longer_works_and_is_cleared_at_the_next_sign_in(client, db_engine):
    token = sign_in(client)
    with Session(db_engine) as session:
        session.scalars(select(LoginSession)).one().expires_at = datetime.now(UTC) - timedelta(minutes=1)
        session.commit()

    assert client.post("/account/rtis/sync", json={}, headers=bearer(token)).status_code == 401
    sign_in(client)
    with Session(db_engine) as session:
        assert len(session.scalars(select(LoginSession)).all()) == 1


# --- the saved list -----------------------------------------------------------------------------


def test_an_rti_saved_on_one_device_is_there_on_another_with_its_reply(client):
    reply = {
        "fileName": "reply.pdf",
        "analysedAt": "2026-11-28T10:00:00.000Z",
        "pages": 1,
        "ocrUsed": False,
        "passages": [{"id": "P-1", "page": 1, "paragraph": 1, "text": "Deposit Rs. 46."}],
        "results": [
            {"requestId": "RQ-001", "label": "FEE_DEMANDED", "explanation": "Rs. 46 is asked.", "evidence": []}
        ],
        "summary": "They want Rs. 46 first.",
        "appealText": "To, The First Appellate Authority",
    }
    entry = rti(filedOn="2026-11-21", registrationNo="DPWDD/R/2026/1", reply=reply)
    sync(client, sign_in(client), [entry])

    saved = sync(client, sign_in(client))["rtis"]

    assert len(saved) == 1
    assert saved[0]["filedOn"] == "2026-11-21"
    assert saved[0]["registrationNo"] == "DPWDD/R/2026/1"
    assert saved[0]["requests"] == entry["requests"]
    assert saved[0]["reply"]["summary"] == "They want Rs. 46 first."
    assert saved[0]["reply"]["passages"] == reply["passages"]
    assert saved[0]["reply"]["appealText"] == reply["appealText"]


def test_nobody_sees_changes_or_deletes_another_accounts_entries(client):
    asha, ravi = sign_in(client), sign_in(client, sub="2002", email="ravi@example.com")
    sync(client, asha, [rti()])

    assert sync(client, ravi)["rtis"] == []
    sync(client, ravi, [rti(title="Mine now", updated="2026-11-25T10:00:00Z")], deletes=["case-1"])
    sync(client, ravi, deletes=["case-1"])

    assert [entry["title"] for entry in sync(client, asha)["rtis"]] == ["Pothole on Ring Road"]


def test_the_later_change_wins_whichever_arrives_first(client):
    token = sign_in(client)
    sync(client, token, [rti(updated="2026-11-25T10:00:00Z", registrationNo="NEW")])

    older = sync(client, token, [rti(updated="2026-11-24T10:00:00Z", registrationNo="OLD")])
    assert older["rtis"][0]["registrationNo"] == "NEW"
    newer = sync(client, token, [rti(updated="2026-11-26T10:00:00+05:30")])
    assert "registrationNo" not in newer["rtis"][0]  # cleared on the device that changed it last


def test_a_clock_running_ahead_does_not_win_for_ever(client, db_engine):
    token = sign_in(client)
    sync(client, token, [rti(updated="2126-01-01T00:00:00Z")])

    with Session(db_engine) as session:
        stored = session.scalars(select(SavedRti)).one().changed_at
        assert stored.replace(tzinfo=UTC) <= datetime.now(UTC)


def test_the_list_is_newest_draft_first(client):
    token = sign_in(client)
    entries = [rti("old", createdAt="2026-10-01T00:00:00Z"), rti("new", createdAt="2026-11-01T00:00:00Z")]

    assert [entry["key"] for entry in sync(client, token, entries)["rtis"]] == ["new", "old"]


def test_deleting_removes_it_and_an_unknown_key_is_harmless(client):
    token = sign_in(client)
    sync(client, token, [rti("a"), rti("b")])

    assert [entry["key"] for entry in sync(client, token, deletes=["a", "never-there"])["rtis"]] == ["b"]


def test_one_entry_that_cannot_be_saved_does_not_stop_the_others(client):
    token = sign_in(client)
    huge = rti("huge", reply={"fileName": "f", "analysedAt": "2026-11-28T10:00:00Z", "pages": 1, "results": [],
                              "passages": [{"id": "P", "page": 1, "paragraph": 1, "text": "x" * 200_001}]})

    result = sync(client, token, [{"key": "broken"}, huge, rti("fine")])

    assert result["rejected"] == ["broken", "huge"]
    assert [entry["key"] for entry in result["rtis"]] == ["fine"]


def test_an_account_holds_a_limited_number_of_entries_but_can_still_change_them(client, monkeypatch):
    monkeypatch.setattr(account_store, "MAX_RTIS", 2)
    token = sign_in(client)

    assert sync(client, token, [rti("a"), rti("b"), rti("c")])["rejected"] == ["c"]
    changed = sync(client, token, [rti("a", updated="2026-11-21T10:00:00Z", registrationNo="R1")])
    assert changed["rejected"] == []
    assert sync(client, token, [rti("c")], deletes=["b"])["rejected"] == []


def test_characters_the_database_cannot_hold_are_dropped(client):
    token = sign_in(client)
    body = '{"upserts": [%s]}' % json.dumps(rti(title="Pot\x00hole \ud83d"))

    response = client.post(
        "/account/rtis/sync", content=body, headers=bearer(token) | {"Content-Type": "application/json"}
    )

    assert response.json()["rtis"][0]["title"] == "Pothole "


def test_everything_else_works_without_signing_in(client, case_id):
    assert client.post(f"/cases/{case_id}/clarify-questions").status_code == 200


# --- the store, on the real database too --------------------------------------------------------


@pytest.fixture(params=["sqlite", "postgres"])
def session(request):
    with database_session(request.param) as session:
        yield session


def test_the_store_round_trip(session):
    identity = GoogleIdentity(sub=f"sub-{uuid4().hex}", email="asha@example.com", name="Asha")
    token, user = account_store.sign_in(identity, session=session)

    assert account_store.user_for_token(token, session=session).id == user.id
    entry = rti(title="Pot\x00hole \ud83d", reply={"fileName": "उत्तर.pdf", "analysedAt": "2026-11-28T10:00:00Z", "pages": 1, "passages": [], "results": []})
    saved, rejected = account_store.sync(user, [entry, rti("b")], [], session=session)
    assert (len(saved), rejected) == (2, [])
    saved, _ = account_store.sync(user, [rti("b", updated="2026-11-24T00:00:00Z", registrationNo="R2")], ["case-1"], session=session)
    assert [(item["key"], item["registrationNo"]) for item in saved] == [("b", "R2")]

    account_store.sign_out(token, session=session)
    assert account_store.user_for_token(token, session=session) is None
