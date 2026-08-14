"""Tests for ML artifact / registry consistency (Phase 2, Task 1).

These are pure-filesystem tests (no database): the scan/delete helpers take a
``tmp_path`` model dir and a list of registry-like rows, so orphans, missing
artifacts and the "never delete the registered artifact" rule are all covered
without touching PostgreSQL.
"""

from types import SimpleNamespace

import pytest

from app.ai.predict import ModelArtifactNotFoundError, load_model_artifact
from app.ai.registry import (
    ARTIFACT_FILENAME,
    OrphanNotFoundError,
    RegisteredArtifactError,
    delete_orphan_artifact,
    scan_artifacts,
)


def _row(version: str, artifact_path: str | None = None):
    return SimpleNamespace(version=version, artifact_path=artifact_path)


def _make_tree(root, versions=("ml-v1", "ml-v2", "ml-v3")) -> None:
    root.mkdir(parents=True, exist_ok=True)
    for version in versions:
        (root / version).mkdir(parents=True, exist_ok=True)
        (root / version / ARTIFACT_FILENAME).write_bytes(b"model")


def test_scan_reports_orphans_not_in_registry(tmp_path):
    _make_tree(tmp_path)
    rows = [_row("ml-v1", str(tmp_path / "ml-v1" / ARTIFACT_FILENAME))]
    report = scan_artifacts(tmp_path, rows)

    assert report["registered"] == [
        {
            "version": "ml-v1",
            "artifact_path": str(tmp_path / "ml-v1" / ARTIFACT_FILENAME),
            "on_disk": True,
        }
    ]
    # ml-v2 and ml-v3 are on disk but not referenced by any registry row.
    assert {o["version"] for o in report["orphan_files"]} == {"ml-v2", "ml-v3"}
    assert all(o["size_bytes"] == 5 for o in report["orphan_files"])
    assert report["missing_files"] == []


def test_scan_flags_missing_registered_artifact(tmp_path):
    _make_tree(tmp_path, versions=("ml-v1",))
    rows = [
        _row("ml-v1", str(tmp_path / "ml-v1" / ARTIFACT_FILENAME)),
        _row("ml-v2", str(tmp_path / "ml-v2" / ARTIFACT_FILENAME)),  # not on disk
    ]
    report = scan_artifacts(tmp_path, rows)

    assert report["missing_files"] == [
        {"version": "ml-v2", "artifact_path": str(tmp_path / "ml-v2" / ARTIFACT_FILENAME)}
    ]
    assert report["registered"][0]["on_disk"] is True
    assert report["registered"][1]["on_disk"] is False
    assert report["orphan_files"] == []


def test_scan_empty_dir_and_empty_registry(tmp_path):
    tmp_path.mkdir(exist_ok=True)
    assert scan_artifacts(tmp_path, []) == {
        "registered": [],
        "orphan_files": [],
        "missing_files": [],
    }


def test_delete_orphan_removes_directory_and_keeps_registered(tmp_path):
    _make_tree(tmp_path)
    rows = [_row("ml-v1", str(tmp_path / "ml-v1" / ARTIFACT_FILENAME))]

    removed = delete_orphan_artifact(tmp_path, "ml-v2", rows)

    assert removed == (tmp_path / "ml-v2" / ARTIFACT_FILENAME).as_posix()
    assert not (tmp_path / "ml-v2").exists()
    # The registered artifact must survive the cleanup.
    assert (tmp_path / "ml-v1" / ARTIFACT_FILENAME).is_file()


def test_delete_registered_artifact_is_refused(tmp_path):
    _make_tree(tmp_path, versions=("ml-v1",))
    rows = [_row("ml-v1", str(tmp_path / "ml-v1" / ARTIFACT_FILENAME))]

    with pytest.raises(RegisteredArtifactError, match="refusing"):
        delete_orphan_artifact(tmp_path, "ml-v1", rows)
    assert (tmp_path / "ml-v1" / ARTIFACT_FILENAME).is_file()


def test_delete_missing_orphan_raises(tmp_path):
    _make_tree(tmp_path, versions=("ml-v1",))
    with pytest.raises(OrphanNotFoundError, match="not found"):
        delete_orphan_artifact(tmp_path, "ml-v2", [])


def test_delete_escapes_model_dir_is_refused(tmp_path):
    _make_tree(tmp_path, versions=("ml-v1",))
    with pytest.raises(ValueError, match="outside"):
        delete_orphan_artifact(tmp_path, "..", [])


def test_load_model_artifact_missing_raises_clear_error():
    model = _row("ml-v1", "no/such/model.joblib")
    with pytest.raises(ModelArtifactNotFoundError, match="missing on disk"):
        load_model_artifact(model)


def test_cleanup_loop_never_deletes_registered_versions(tmp_path):
    """Mirror scripts/cleanup_ml_artifacts.py: registered versions are skipped.

    The script iterates orphan_files from scan_artifacts and calls
    delete_orphan_artifact — which must refuse registered versions even if a
    caller mistakenly passes one.
    """
    _make_tree(tmp_path, versions=("ml-v1", "ml-v2"))
    rows = [_row("ml-v1", str(tmp_path / "ml-v1" / ARTIFACT_FILENAME))]
    report = scan_artifacts(tmp_path, rows)

    # Only orphans appear in the delete candidate list.
    assert {o["version"] for o in report["orphan_files"]} == {"ml-v2"}
    assert "ml-v1" not in {o["version"] for o in report["orphan_files"]}

    for orphan in report["orphan_files"]:
        delete_orphan_artifact(tmp_path, orphan["version"], rows)

    # Registered artifact survives; orphan is gone.
    assert (tmp_path / "ml-v1" / ARTIFACT_FILENAME).is_file()
    assert not (tmp_path / "ml-v2").exists()

    # Direct attempt against the registered version is still refused.
    with pytest.raises(RegisteredArtifactError):
        delete_orphan_artifact(tmp_path, "ml-v1", rows)
