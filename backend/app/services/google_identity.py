"""Checks the ID token Google's sign-in button gives the browser.

The token is a JWT signed by Google. It is accepted only if Google's current public key verifies
the signature, it was made for this site (its audience is our client id), Google issued it, and it
has not expired. Nothing is sent to Google about the person signing in: only its public keys are
fetched, and kept for an hour.
"""

import threading
import time
from dataclasses import dataclass

import httpx
import jwt

KEYS_URL = "https://www.googleapis.com/oauth2/v3/certs"
ISSUERS = {"accounts.google.com", "https://accounts.google.com"}
KEYS_FRESH_SECONDS = 3600
# A token naming an unknown key makes the keys be fetched again (Google rotates them), but not
# more often than this, so made-up tokens cannot make the server call Google over and over.
REFETCH_SECONDS = 60
CLOCK_LEEWAY_SECONDS = 30


class InvalidCredential(ValueError):
    """The token is not a valid sign-in for this site."""


class GoogleUnavailable(RuntimeError):
    """Google's public keys could not be fetched, so no token can be checked right now."""


@dataclass(frozen=True)
class GoogleIdentity:
    sub: str
    email: str
    name: str


_lock = threading.Lock()
_keys: dict[str, jwt.PyJWK] = {}
_fetched_at: float | None = None


def verify(credential: str, client_id: str) -> GoogleIdentity:
    try:
        header = jwt.get_unverified_header(credential)
    except jwt.InvalidTokenError as error:
        raise InvalidCredential("not a JWT") from error
    key_id = header.get("kid")
    if header.get("alg") != "RS256" or not isinstance(key_id, str):
        raise InvalidCredential("not signed the way Google signs")
    key = _key(key_id)
    if key is None:
        raise InvalidCredential("not signed by a key of Google's")
    try:
        claims = jwt.decode(
            credential,
            key,
            algorithms=["RS256"],
            audience=client_id,
            leeway=CLOCK_LEEWAY_SECONDS,
            options={"require": ["aud", "exp", "iat", "iss", "sub"]},
        )
    except jwt.InvalidTokenError as error:
        raise InvalidCredential(str(error)) from error
    sub, email = claims["sub"], claims.get("email")
    if claims["iss"] not in ISSUERS or not isinstance(sub, str) or not sub or len(sub) > 255:
        raise InvalidCredential("not issued by Google")
    if not isinstance(email, str) or not email or len(email) > 320:
        raise InvalidCredential("no email address")
    name = claims.get("name")
    name = name.strip() if isinstance(name, str) else ""
    return GoogleIdentity(sub=sub, email=email, name=(name or email.split("@")[0])[:200])


def _key(key_id: str) -> jwt.PyJWK | None:
    global _keys, _fetched_at
    with _lock:
        age = None if _fetched_at is None else time.monotonic() - _fetched_at
        stale = age is None or age > KEYS_FRESH_SECONDS
        unknown = key_id not in _keys and (age is None or age > REFETCH_SECONDS)
        if stale or unknown:
            try:
                _keys = _fetch_keys()
                _fetched_at = time.monotonic()
            except (httpx.HTTPError, jwt.PyJWTError, ValueError) as error:
                # Keys already held still verify what they signed, so a hiccup does not stop sign-in.
                if key_id not in _keys:
                    raise GoogleUnavailable("Google's keys could not be fetched") from error
        return _keys.get(key_id)


def _fetch_keys() -> dict[str, jwt.PyJWK]:
    response = httpx.get(KEYS_URL, timeout=10)
    response.raise_for_status()
    key_set = jwt.PyJWKSet.from_dict(response.json())
    return {key.key_id: key for key in key_set.keys if key.key_id}
