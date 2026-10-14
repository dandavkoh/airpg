"""Atomic files and safe paths (TI-02, architecture §8.2).

Legacy wrote 19 files in parallel with plain `writeFile` (`Utils.js:1352`); a crash in
between left a mixed save. Here a file is either the old or the new version, never half.
"""

import os
import re
import uuid
from pathlib import Path

from app.core.errors import AppError, ErrorCode
from app.domain.ids import ID_PATTERN

_ID = re.compile(ID_PATTERN)


def check_id(value: str) -> str:
    """ASCII `[a-z0-9-]` only: no separators, dots, absolute paths or look-alike Unicode."""
    if not isinstance(value, str) or not _ID.fullmatch(value):
        raise AppError(
            ErrorCode.VALIDATION_ERROR, 422, "Invalid id", f"{value!r} is not a valid id"
        )
    return value


def safe_path(base: Path, *ids: str, suffix: str = "") -> Path:
    """`base/id1/id2…<suffix>`, built only from validated ids and verified to stay inside
    `base` (defence in depth: the id check alone already excludes traversal)."""
    root = base.resolve()
    path = root.joinpath(*(check_id(i) for i in ids))
    path = path.with_name(path.name + suffix) if suffix else path
    if not path.resolve().is_relative_to(root):
        raise AppError(ErrorCode.VALIDATION_ERROR, 422, "Invalid id", "path escapes the data dir")
    return path


def atomic_write(path: Path, data: bytes) -> None:
    """Temp file in the same directory -> fsync -> os.replace -> fsync of the directory."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.{uuid.uuid4().hex}.tmp")
    try:
        with tmp.open("xb") as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)  # only left over when something failed before replace
    fsync_dir(path.parent)


def fsync_dir(directory: Path) -> None:
    """Makes renames and creations in `directory` durable. Windows cannot open a directory
    for fsync; NTFS journals the rename itself."""
    if os.name == "nt":
        return
    fd = os.open(directory, os.O_RDONLY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def move(source: Path, target: Path) -> None:
    """Atomic rename (same filesystem: everything lives under DATA_DIR)."""
    target.parent.mkdir(parents=True, exist_ok=True)
    if target.exists():
        raise FileExistsError(target)
    os.replace(source, target)
    fsync_dir(source.parent)
    fsync_dir(target.parent)
