from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

# The .env file lives at the repo root, shared with the Vite frontend.
REPO_ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=REPO_ROOT / ".env", extra="ignore")

    # No credential-bearing default: the database URL must come from .env or the environment.
    database_url: str = ""
    llm_api_key: str = ""
    llm_model: str = ""
    # Off by default so tests and local runs without an API key stay offline and
    # deterministic; the mock drafting logic is used until this is explicitly enabled.
    use_llm_drafting: bool = False
    # Off by default: needs a real database with the corpus loaded (see README). Until set,
    # public-info-check uses the deterministic mock.
    use_public_info_lookup: bool = False
    # Off by default: needs the corpus loaded, and loads the 1.3 GB embedding model into the API.
    # When set (with use_llm_drafting), each generated request cites the manual passage it rests on.
    use_corpus_citations: bool = False
    # Both set: the API embeds search queries on Cloudflare Workers AI (the same model, free)
    # instead of loading it, so it fits a 512 MB server. See app.services.embeddings.
    cloudflare_account_id: str = ""
    cloudflare_api_token: str = ""
    # The OAuth client id of "Sign in with Google" (public, not a secret), the same one the website
    # is built with as VITE_GOOGLE_CLIENT_ID. Empty: signing in is off, and all else works.
    google_client_id: str = ""
    # Tavily's search API key (app.services.web_search): the "search official websites" button
    # for a request nothing else found. Empty: the button answers that web search is not set up.
    tavily_api_key: str = ""
    # Off by default: a paid Groq call, reached only for a scanned page PaddleOCR still can't
    # read (empty or garbled) after preprocessing -- not a replacement for PaddleOCR, a fallback
    # for the pages it genuinely fails on. Needs a vision-capable model name in vision_model.
    use_vision_ocr: bool = False
    vision_model: str = ""
    cors_origins: list[str] = ["http://localhost:5173", "http://127.0.0.1:5173"]
    # Also allowed: browser origins matching this regular expression, e.g. every Vercel address of
    # the site (the production domain plus each deployment's own URL). Empty: none.
    cors_origin_regex: str = ""


@lru_cache
def get_settings() -> Settings:
    return Settings()
