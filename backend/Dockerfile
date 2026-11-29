# Pinned to Debian 12 (bookworm) rather than the floating "slim" tag (now Debian 13/trixie): a
# more established target for prebuilt ML wheels like paddlepaddle's, confirmed working here.
# (The paddlepaddle==2.6.2 segfault on import hit on both trixie and bookworm alike -- the actual
# fix was pinning paddlepaddle itself to 3.3.1, see requirements.txt.)
FROM python:3.12-slim-bookworm

# true (the default): the image carries PyTorch and the embedding model, for a server with a few GB
# of memory and for docker compose. false: neither, for a 512 MB server that embeds on Cloudflare
# (CLOUDFLARE_ACCOUNT_ID and CLOUDFLARE_API_TOKEN, see app.services.embeddings). Render passes
# its environment variables in as build args, so LOCAL_EMBEDDINGS=false there is enough.
ARG LOCAL_EMBEDDINGS=true

# Hosts such as Hugging Face Spaces run the container as user 1000, so the app runs as that user
# everywhere, and owns the model cache below.
RUN useradd --create-home --uid 1000 app

WORKDIR /srv

# libgomp1: the OpenMP runtime paddlepaddle's compiled core links against but the slim base
# image doesn't ship; without it, `import paddle` fails before any Python code of ours runs.
# The rest: paddleocr pulls in full opencv-python (not just the -headless build we ask for
# ourselves), which links against a desktop X11/GL stack that is never actually used headless but
# still has to load at import time.
RUN apt-get update && apt-get install --no-install-recommends -y \
        libgomp1 libglib2.0-0 libsm6 libxext6 libxrender1 libgl1 libxcb1 \
    && rm -rf /var/lib/apt/lists/*

# With local embeddings: the CPU build of PyTorch first, as in CI (sentence-transformers would
# otherwise pull the CUDA build, gigabytes bigger), then everything. Without: everything except
# sentence-transformers, which is only imported when the model is loaded.
COPY requirements.txt .
RUN if [ "$LOCAL_EMBEDDINGS" = "true" ]; then \
        pip install --no-cache-dir torch --index-url https://download.pytorch.org/whl/cpu \
        && pip install --no-cache-dir -r requirements.txt; \
    else \
        grep -v '^sentence-transformers' requirements.txt > /tmp/requirements.txt \
        && pip install --no-cache-dir -r /tmp/requirements.txt; \
    fi

# The embedding model (BAAI/bge-large-en-v1.5, about 1.3 GB) is part of the image, so starting
# the server never downloads it; offline afterwards, so loading it never calls the Hub either.
ENV HF_HOME=/srv/.cache/huggingface
RUN mkdir -p /srv/.cache && if [ "$LOCAL_EMBEDDINGS" = "true" ]; then \
        python -c "from sentence_transformers import SentenceTransformer; SentenceTransformer('BAAI/bge-large-en-v1.5', device='cpu')"; \
    fi && chown -R app:app /srv/.cache
ENV HF_HUB_OFFLINE=1

COPY app ./app
# app.services.live_fetch reuses the text extractors and the official-domain rule from ingest/.
COPY ingest ./ingest
# app.services.live_sources reads this at request time; nothing else under data/ is needed here.
COPY data/live_sources.csv ./data/live_sources.csv
# The migrations, run at start (below).
COPY alembic.ini ./
COPY migrations ./migrations

USER app
# PaddleOCR (ingest.extract) downloads its detection/recognition model weights the first time a
# scanned page is OCR'd, caching them under this user's home directory afterwards -- unlike the
# embedding model above, they are not baked into the image, so the running container needs
# outbound internet the first time it OCRs a page.
EXPOSE 8000
# Brings the database schema up to date, then serves on $PORT (8000 unless the host sets one).
# docker-compose.yml replaces this with its own command (with --reload) for local development.
CMD ["sh", "-c", "alembic upgrade head && exec uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000}"]
