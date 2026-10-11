# Minimal backend image (B0). Compose, healthcheck and read-only rootfs follow in phase I1.
FROM python:3.12-slim

COPY --from=ghcr.io/astral-sh/uv:0.10.10 /uv /bin/uv
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy

WORKDIR /app
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev
COPY app ./app

RUN useradd --system --uid 10001 app && mkdir /data && chown app /data
USER app
ENV PATH="/app/.venv/bin:$PATH" DATA_DIR=/data

EXPOSE 8000
# 0.0.0.0 is required inside the container; the host port is bound to 127.0.0.1 by compose (I1).
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
