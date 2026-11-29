"""Optional sign-in with Google, and the My RTIs list kept in the account.

Nothing else in the API needs an account: every other route works the same without one.
"""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Response, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app import account_store
from app.config import get_settings
from app.models import User
from app.routers.cases import SessionDep
from app.schemas.accounts import Account, GoogleSignIn, SignedIn, SyncBody, SyncResult
from app.services import google_identity

router = APIRouter(tags=["accounts"])

BearerDep = Annotated[HTTPAuthorizationCredentials | None, Depends(HTTPBearer(auto_error=False))]


def require_user(bearer: BearerDep, session: SessionDep) -> User:
    """Dependency for every account route: 401 unless the request carries a live session token."""
    user = account_store.user_for_token(bearer.credentials, session=session) if bearer else None
    if user is None:
        raise HTTPException(
            status.HTTP_401_UNAUTHORIZED, "Sign in first.", headers={"WWW-Authenticate": "Bearer"}
        )
    return user


UserDep = Annotated[User, Depends(require_user)]


@router.post("/auth/google", response_model=SignedIn)
def sign_in_with_google(body: GoogleSignIn, session: SessionDep) -> SignedIn:
    client_id = get_settings().google_client_id.strip()
    if not client_id:
        raise HTTPException(501, "Google sign-in is not set up on this server.")
    try:
        identity = google_identity.verify(body.credential, client_id)
    except google_identity.InvalidCredential as error:
        raise HTTPException(
            status.HTTP_401_UNAUTHORIZED, "Google sign-in could not be verified. Please try again."
        ) from error
    except google_identity.GoogleUnavailable as error:
        # Not 502, 503 or 504: those mean a sleeping server to the site (src/apiFetch.ts).
        raise HTTPException(500, "Google could not be reached. Please try again in a minute.") from error
    token, user = account_store.sign_in(identity, session=session)
    return SignedIn(token=token, account=Account(name=user.name, email=user.email))


@router.post("/auth/sign-out", status_code=status.HTTP_204_NO_CONTENT)
def sign_out(bearer: BearerDep, session: SessionDep) -> Response:
    if bearer:
        account_store.sign_out(bearer.credentials, session=session)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/account/rtis/sync", response_model=SyncResult)
def sync_rtis(body: SyncBody, user: UserDep, session: SessionDep) -> SyncResult:
    rtis, rejected = account_store.sync(user, body.upserts, body.deletes, session=session)
    return SyncResult(rtis=rtis, rejected=rejected)
