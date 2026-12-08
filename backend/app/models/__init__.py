"""Importing this package registers every table on app.db.Base.metadata."""

from app.models.accounts import LoginSession, SavedRti, User
from app.models.cases import Case
from app.models.documents import Document
from app.models.passages import Passage
from app.models.pwd_snapshots import PwdCategorySnapshot
from app.models.requests import CaseRequest
from app.models.sources import Source
from app.models.web_searches import WebSearchCache

__all__ = ["Case", "CaseRequest", "Document", "LoginSession", "Passage", "PwdCategorySnapshot", "SavedRti", "Source", "User", "WebSearchCache"]
