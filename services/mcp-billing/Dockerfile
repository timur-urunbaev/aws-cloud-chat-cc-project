# Built from the repository root: docker build -f services/mcp-billing/Dockerfile .
FROM python:3.12-slim AS build
COPY --from=ghcr.io/astral-sh/uv:0.14.0 /uv /bin/uv
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never UV_PROJECT_ENVIRONMENT=/app/.venv
WORKDIR /src/mcp-billing
COPY services/mcp-common ../mcp-common
COPY services/mcp-billing/pyproject.toml services/mcp-billing/uv.lock ./
RUN uv sync --frozen --no-dev --no-editable

FROM python:3.12-slim
RUN useradd --system --uid 10001 app
WORKDIR /app
COPY --from=build /app/.venv .venv
COPY fixtures fixtures
COPY services/mcp-billing/app app
ENV PATH=/app/.venv/bin:$PATH PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 FIXTURES_DIR=/app/fixtures
USER app
CMD ["python", "-m", "app"]
