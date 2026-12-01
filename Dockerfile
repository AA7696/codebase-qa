# One image for the API and the indexing worker (Step 8.5b): same code, different command.
#   API:    uvicorn app.main:app --host 0.0.0.0 --port 8000 --no-access-log   (the default)
#   Worker: python -m app.worker
FROM python:3.10.19-slim-bookworm

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    HF_HOME=/opt/huggingface

# git: the worker clones repositories to index them.
RUN apt-get update \
    && apt-get install -y --no-install-recommends git ca-certificates \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# PyTorch's CPU build first (much smaller than the default, and the server has no GPU),
# named exactly (+cpu) so its dependencies still come from the normal index; then everything
# else, with torch already satisfied.
COPY requirements.txt .
RUN pip install --extra-index-url https://download.pytorch.org/whl/cpu torch==2.14.1+cpu \
    && pip install -r requirements.txt

# Download the embedding model at build time, so containers start without the internet.
RUN python -c "from sentence_transformers import SentenceTransformer; SentenceTransformer('all-MiniLM-L6-v2')"
ENV HF_HUB_OFFLINE=1 \
    TRANSFORMERS_OFFLINE=1

COPY alembic.ini .
COPY migrations/ migrations/
COPY app/ app/
COPY scripts/ scripts/

# Run as a normal user, not root.
RUN useradd --create-home --uid 10001 appuser
USER appuser

EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--no-access-log"]
