import threading
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import get_settings
from app.routers import accounts, cases, drafting, geocode, responses, review, text_extract, web_search
from app.services import embeddings, pwd_road_projects


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    settings = get_settings()
    if settings.cloudflare_account_id and settings.cloudflare_api_token:
        # A small server: the same model runs on Cloudflare instead of in this process.
        embeddings.use_cloudflare(settings.cloudflare_account_id, settings.cloudflare_api_token)
    else:
        embeddings.use_cpu()  # see app.services.embeddings: MPS crashes from worker threads
    if settings.use_corpus_citations and settings.use_llm_drafting:
        # Loading the embedding model takes a while; do it now, off the request path.
        threading.Thread(target=embeddings.warm_up, name="embedding-warm-up", daemon=True).start()
    stop_refreshing = threading.Event()
    if settings.use_public_info_lookup:
        # Reading the road categories of the live PWD feed takes ~15 s: do it now, off the request
        # path, and again before each copy expires, so no citizen waits for it.
        threading.Thread(
            target=pwd_road_projects.keep_fresh, args=(stop_refreshing,), name="pwd-projects-refresh", daemon=True
        ).start()
    yield
    stop_refreshing.set()


app = FastAPI(title="RTI Copilot API", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=get_settings().cors_origins,
    allow_origin_regex=get_settings().cors_origin_regex or None,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(accounts.router)
app.include_router(cases.router)
app.include_router(drafting.router)
app.include_router(geocode.router)
app.include_router(responses.router)
app.include_router(review.router)
app.include_router(text_extract.router)
app.include_router(web_search.router)


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}
