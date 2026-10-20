"""JSON logging to stdout with request context and secret redaction."""

import json
import logging
import os
import re
import sys
from contextvars import ContextVar
from datetime import UTC, datetime

request_id_var: ContextVar[str | None] = ContextVar("request_id", default=None)

_SECRET_ENV_NAME = re.compile(r"(_KEY|_TOKEN|_SECRET)$", re.IGNORECASE)
_SECRET_PATTERNS = [
    re.compile(r"(?i)(authorization[\"']?\s*[:=]\s*[\"']?)(?:bearer\s+)?[^\s\"',}]+"),
    re.compile(r"(?i)(\w*(?:_key|_token|_secret)[\"']?\s*[:=]\s*[\"']?)[^\s\"',}]+"),
    re.compile(r"()\bsk-[A-Za-z0-9_-]{16,}"),  # OpenAI/OpenRouter/Anthropic style keys
]
# litellm_redacted: LiteLLM stamps records its secret filter has seen (an object, no data)
_RESERVED = set(vars(logging.makeLogRecord({}))) | {
    "message",
    "asctime",
    "color_message",
    "litellm_redacted",
}
_registered: set[str] = set()


def register_secret(value: str) -> None:
    """Mask this exact value in every log line (e.g. provider keys from AI_PROVIDERS)."""
    if len(value) >= 8:
        _registered.add(value)


def _secret_values() -> list[str]:
    # ponytail: scans os.environ per record; cache if logging volume ever matters.
    env = [v for k, v in os.environ.items() if _SECRET_ENV_NAME.search(k) and len(v) >= 8]
    return [*_registered, *env]


def redact(text: str) -> str:
    for value in _secret_values():
        text = text.replace(value, "***")
    for pattern in _SECRET_PATTERNS:
        text = pattern.sub(r"\1***", text)
    return text


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        data: dict[str, object] = {
            "ts": datetime.fromtimestamp(record.created, UTC).isoformat(),
            "level": record.levelname.lower(),
            "event": record.getMessage(),
            "logger": record.name,
            "request_id": request_id_var.get(),
        }
        data.update({k: v for k, v in vars(record).items() if k not in _RESERVED})
        if record.exc_info:
            data["exc"] = self.formatException(record.exc_info)
        line = json.dumps(
            {k: redact(v) if isinstance(v, str) else v for k, v in data.items()}, default=str
        )
        # Second pass catches secret values inside non-string extras.
        for value in _secret_values():
            line = line.replace(value, "***")
        return line


def configure_logging() -> None:
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(JsonFormatter())
    root = logging.getLogger()
    root.handlers = [h for h in root.handlers if not isinstance(h.formatter, JsonFormatter)]
    root.addHandler(handler)
    root.setLevel(logging.INFO)
    for name in ("uvicorn", "uvicorn.error", "uvicorn.access"):
        logger = logging.getLogger(name)
        logger.handlers.clear()
        logger.propagate = True
    logging.getLogger("uvicorn.access").setLevel(logging.WARNING)  # requests are logged by us
