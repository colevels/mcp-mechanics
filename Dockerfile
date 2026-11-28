FROM ghcr.io/astral-sh/uv:python3.12-bookworm-slim

WORKDIR /app
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy

COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project

COPY server.py ./
COPY skills ./skills

CMD ["sh", "-c", "exec /app/.venv/bin/uvicorn server:app --host 0.0.0.0 --port ${PORT:-8080}"]
