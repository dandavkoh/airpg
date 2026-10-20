# Backend image. Targets: `runtime` (default, last stage), `dev` (debugpy and --reload,
# compose.dev.yaml) and `e2e` (fake AI for the E2E suite, compose.e2e.yaml).
# Only `e2e` copies tests/; secrets come from env at runtime only.
FROM python:3.12-slim AS build

COPY --from=ghcr.io/astral-sh/uv:0.10.10 /uv /bin/uv
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never

WORKDIR /app
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project
COPY app ./app
# Bytecode at build time: the root filesystem is read-only at runtime.
RUN python -m compileall -q app


FROM build AS dev
# Dev group (debugpy); the source is mounted over /app/app by compose.dev.yaml.
RUN uv sync --frozen --no-install-project
RUN useradd --system --uid 10001 app && mkdir /data && chown app /data
USER app
ENV PATH="/app/.venv/bin:$PATH" DATA_DIR=/data PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
EXPOSE 8000 5678
# The debugger listens on 5678 without waiting; compose publishes it on 127.0.0.1 only.
CMD ["python", "-m", "debugpy", "--listen", "0.0.0.0:5678", "-m", "uvicorn", "app.main:app", \
     "--host", "0.0.0.0", "--port", "8000", "--reload"]


FROM build AS e2e
RUN uv sync --frozen --no-install-project
COPY tests ./tests
RUN useradd --system --uid 10001 app && mkdir /data && chown app /data
USER app
ENV PATH="/app/.venv/bin:$PATH" DATA_DIR=/data APP_ENV=test AI_FAKE_SCRIPT=/tmp/fake-ai.json \
    E2E_BACKEND_HOST=0.0.0.0 E2E_BACKEND_PORT=8000
EXPOSE 8000
CMD ["python", "-m", "tests.e2e_server", "--write-script"]


FROM python:3.12-slim AS runtime

WORKDIR /app
COPY --from=build /app/.venv ./.venv
COPY --from=build /app/app ./app

RUN useradd --system --uid 10001 app && mkdir /data && chown app /data
USER app
ENV PATH="/app/.venv/bin:$PATH" DATA_DIR=/data PYTHONUNBUFFERED=1

EXPOSE 8000
# 0.0.0.0 is required inside the container; compose binds the host port to 127.0.0.1 only.
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
