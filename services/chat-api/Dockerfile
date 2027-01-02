# Built from the repository root: docker build -f services/chat-api/Dockerfile .
FROM python:3.12-slim AS build
COPY --from=ghcr.io/astral-sh/uv:0.14.0 /uv /bin/uv
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never UV_PROJECT_ENVIRONMENT=/app/.venv
WORKDIR /src/chat-api
COPY services/api-common ../api-common
COPY services/chat-api/pyproject.toml services/chat-api/uv.lock ./
RUN uv sync --frozen --no-dev --no-editable

FROM python:3.12-slim
# RDS certificates are signed by Amazon's own CA.
ADD --chmod=644 https://truststore.pki.rds.amazonaws.com/global/global-bundle.pem /etc/ssl/certs/rds-global-bundle.pem
RUN useradd --system --uid 10001 app
WORKDIR /app
COPY --from=build /app/.venv .venv
COPY services/chat-api/alembic.ini ./
COPY services/chat-api/migrations migrations
COPY services/chat-api/app app
ENV PATH=/app/.venv/bin:$PATH PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
USER app
CMD ["python", "-m", "app"]
