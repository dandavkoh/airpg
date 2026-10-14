import os
from pathlib import Path

import pytest

from app.core.errors import AppError
from app.persistence import json_store
from app.persistence.json_store import atomic_write, safe_path


@pytest.mark.feature("TI-02")
def test_atomic_write_replaces_the_whole_file_and_leaves_no_temp_files(tmp_path: Path) -> None:
    target = tmp_path / "sub" / "state.json"
    atomic_write(target, b"old")
    atomic_write(target, b"new")
    assert target.read_bytes() == b"new"
    assert [p.name for p in target.parent.iterdir()] == ["state.json"]


@pytest.mark.feature("TI-02")
@pytest.mark.parametrize("failing", ["replace", "fsync"])
def test_a_crash_before_replace_leaves_the_old_file_intact(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, failing: str
) -> None:
    target = tmp_path / "state.json"
    atomic_write(target, b"old state")

    def crash(*args: object) -> None:
        raise OSError("simulated crash")

    monkeypatch.setattr(json_store.os, failing, crash)
    with pytest.raises(OSError, match="simulated crash"):
        atomic_write(target, b"half-written new state")
    monkeypatch.undo()
    assert target.read_bytes() == b"old state"
    assert [p.name for p in tmp_path.iterdir()] == ["state.json"]


@pytest.mark.feature("TI-06")
@pytest.mark.parametrize(
    "bad",
    [
        "../escape",
        "..",
        ".",
        "",
        "/etc/passwd",
        "a/b",
        "a\\b",
        "Campaign",
        "a_b",
        "café",  # non-ASCII letter
        "ａｂｃ",  # full-width look-alikes
        "１２３",  # full-width digits
        "a․․b",  # one-dot leader, looks like ..
        "abc\n",
        "a\x00b",
        "-leading-dash",
        "x" * 65,
    ],
)
def test_path_attacks_are_rejected(tmp_path: Path, bad: str) -> None:
    with pytest.raises(AppError) as error:
        safe_path(tmp_path, bad)
    assert error.value.code == "validation_error"
    assert list(tmp_path.iterdir()) == []


@pytest.mark.feature("TI-06")
def test_a_symlink_out_of_the_data_dir_is_rejected(tmp_path: Path) -> None:
    data, outside = tmp_path / "data", tmp_path / "outside"
    data.mkdir()
    outside.mkdir()
    try:
        os.symlink(outside, data / "evil", target_is_directory=True)
    except OSError as exc:  # Windows without developer mode: no right to create symlinks
        pytest.skip(f"symlinks not available: {exc}")
    with pytest.raises(AppError, match="Invalid id"):
        safe_path(data, "evil", "state")
    assert safe_path(data, "good-id", "state") == data.resolve() / "good-id" / "state"
