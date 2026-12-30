FROM python:3.12-slim

# Copy uv binary directly from Astral's official image (fast & clean)
COPY --from=ghcr.io/astral-sh/uv:latest /uv /usr/local/bin/uv

WORKDIR /app

# Copy dependency files first so Docker caches installs between code edits
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev

# Copy application code and runbooks
COPY app/ ./app/

# Expose FastAPI port
EXPOSE 8000

# Ensure SQLite DB is initialized, then start Uvicorn bound to 0.0.0.0
CMD ["sh", "-c", "uv run python -m app.database && uv run uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000}"]