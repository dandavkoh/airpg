"""Image files (FP-130, FP-131; architecture §8.1, §12): `images/<id>.<ext>` in the data dir.

Every image, uploaded or generated, passes `sniff`: the type comes from the bytes, not from
the request; the file must be complete with nothing after its end marker, and markup or
script signatures anywhere are refused (polyglot files that a browser could run as HTML).
It is stored under a generated id; the original name is never used.
"""

import json
import re
import secrets
import struct
import zlib
from pathlib import Path
from typing import Any

from app.core.errors import AppError, ErrorCode
from app.persistence.json_store import atomic_write, check_id

MAX_IMAGE_BYTES = 10 * 1024 * 1024
TYPES = {"image/png": "png", "image/jpeg": "jpg", "image/webp": "webp", "image/gif": "gif"}
# ponytail: a signature scan, not a decoder; re-encoding (Pillow) would be stronger but is a
# new dependency. Random image bytes hit one of these by chance about once in 10^5 MB.
_MARKUP = re.compile(
    rb"<(script|html|svg[\s>]|\?php|!doctype|iframe|body[\s>])|javascript:", re.IGNORECASE
)


def refused(detail: str) -> AppError:
    return AppError(ErrorCode.UNSUPPORTED_MEDIA, 415, "Unsupported image", detail)


def _png(data: bytes) -> bool:
    pos = 8
    while pos + 12 <= len(data):
        length: int = struct.unpack(">I", data[pos : pos + 4])[0]
        kind = data[pos + 4 : pos + 8]
        end = pos + 12 + length
        if end > len(data):
            return False
        crc: int = struct.unpack(">I", data[end - 4 : end])[0]
        if zlib.crc32(data[pos + 4 : end - 4]) != crc:
            return False
        if kind == b"IEND":
            return end == len(data)
        pos = end
    return False


def _riff(data: bytes) -> bool:
    size: int = struct.unpack("<I", data[4:8])[0]
    return size + 8 == len(data)


def sniff(data: bytes) -> str:
    """The media type of a well-formed PNG, JPEG, WebP or GIF; raises 415 otherwise."""
    if not data:
        raise refused("empty file")
    if _MARKUP.search(data):
        raise refused("markup or script inside the image")
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        if not _png(data):
            raise refused("broken PNG or data after its end")
        return "image/png"
    if data.startswith(b"\xff\xd8\xff"):
        if not data.endswith(b"\xff\xd9"):
            raise refused("broken JPEG or data after its end")
        return "image/jpeg"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        if not _riff(data):
            raise refused("broken WebP or data after its end")
        return "image/webp"
    if data[:6] in (b"GIF87a", b"GIF89a"):
        if not data.endswith(b"\x3b"):
            raise refused("broken GIF or data after its end")
        return "image/gif"
    raise refused("not a PNG, JPEG, WebP or GIF image")


class ImageStore:
    def __init__(self, data_dir: Path) -> None:
        self.directory = data_dir / "images"

    def save(self, data: bytes) -> str:
        """Checks and stores the image; returns its new id."""
        if len(data) > MAX_IMAGE_BYTES:
            raise AppError(
                ErrorCode.UPLOAD_TOO_LARGE,
                413,
                "Image too large",
                f"at most {MAX_IMAGE_BYTES} bytes",
            )
        extension = TYPES[sniff(data)]
        image_id = f"img-{secrets.token_hex(12)}"
        atomic_write(self.directory / f"{image_id}.{extension}", data)
        return image_id

    def load_jobs(self) -> list[dict[str, Any]]:
        """B8-12: the image job list (JSON objects; the service validates them)."""
        path = self.directory / "jobs.json"
        return list(json.loads(path.read_text(encoding="utf-8"))) if path.is_file() else []

    def save_jobs(self, jobs: list[dict[str, Any]]) -> None:
        atomic_write(self.directory / "jobs.json", json.dumps(jobs).encode())

    def find(self, image_id: str) -> tuple[Path, str] | None:
        check_id(image_id)
        for media_type, extension in TYPES.items():
            path = self.directory / f"{image_id}.{extension}"
            if path.is_file():
                return path, media_type
        return None
