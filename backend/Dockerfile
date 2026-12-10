FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    UV_NO_PROGRESS=1 \
    UV_LINK_MODE=copy \
    VIRTUAL_ENV=/app/.venv \
    PATH="/app/.venv/bin:$PATH"

WORKDIR /app

# Reproducible installs: pinned uv version + frozen uv.lock.
# (Previously `uv pip install -r pyproject.toml` floated to latest versions.)
COPY --from=ghcr.io/astral-sh/uv:0.13.9 /uv /uvx /bin/

# Dependency layer first (cached unless pyproject.toml/uv.lock change).
# Never bake secrets into the image; runtime configuration comes from env/files.
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project

COPY . .
RUN uv sync --frozen --no-dev

RUN groupadd --system --gid 1000 chronomate \
    && useradd --system --uid 1000 --gid chronomate --create-home --home-dir /app chronomate \
    && mkdir -p /var/lib/chronomate/uploads \
    && chown -R chronomate:chronomate /var/lib/chronomate /app

USER chronomate

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
    CMD ["python", "-c", "import sys,urllib.request; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/api/v1/health',timeout=3).status==200 else 1)"]

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
