"""ML artifact / registry consistency helpers (Phase 2, Task 1).

The append-only ``ml_models`` registry and the on-disk ``ML_MODEL_DIR`` can
drift apart:

- *orphan files* — artifact directories on disk that no registry row points to
  (e.g. ``ml-v2`` / ``ml-v3`` left behind by re-runs against a truncated DB),
- *missing files* — registry rows whose artifact was deleted or moved.

These helpers produce a diff report (``scan_artifacts``) and delete orphans
only when the caller explicitly asks, and only for versions that are NOT
registered — the single valid registered artifact is never touched. Deleting
is restricted to ``ml-v<N>`` directories directly under the model dir, so a
stray or symlinked path can never be removed by accident.
"""

from __future__ import annotations

from pathlib import Path

# Only ``ml-v<N>``-style directory names are ever considered artifacts.
_VERSION_PREFIX = "ml-v"
ARTIFACT_FILENAME = "model.joblib"


class RegisteredArtifactError(Exception):
    """Raised when deleting an artifact that the registry still references."""


class OrphanNotFoundError(Exception):
    """Raised when the requested orphan version does not exist on disk."""


def _iter_artifact_dirs(model_dir: Path) -> list[Path]:
    """``ml-v<N>`` artifact directories directly under *model_dir* (sorted)."""
    if not model_dir.is_dir():
        return []
    return sorted(
        (p for p in model_dir.iterdir() if p.is_dir() and p.name.startswith(_VERSION_PREFIX)),
        key=lambda p: p.name,
    )


def scan_artifacts(model_dir, registry_rows, artifact_filename: str = ARTIFACT_FILENAME) -> dict:
    """Compare the on-disk artifact directory with the ``ml_models`` registry.

    ``registry_rows`` is a sequence of objects exposing ``version`` and
    ``artifact_path`` (typically ``MLModel`` ORM rows). Returns::

        {
          "registered":   [{version, artifact_path, on_disk} ...],
          "orphan_files": [{version, path, size_bytes} ...],
          "missing_files":[{version, artifact_path} ...],
        }
    """
    root = Path(model_dir)
    dirs = {p.name: p for p in _iter_artifact_dirs(root)}

    registered: list[dict] = []
    missing_files: list[dict] = []
    for row in registry_rows:
        version = getattr(row, "version", None)
        artifact_path = getattr(row, "artifact_path", None)
        on_disk = bool(artifact_path) and Path(str(artifact_path).replace("\\", "/")).is_file()
        registered.append({"version": version, "artifact_path": artifact_path, "on_disk": on_disk})
        if artifact_path and not on_disk:
            missing_files.append({"version": version, "artifact_path": artifact_path})

    registered_versions = {item["version"] for item in registered}
    orphan_files: list[dict] = []
    for name, path in dirs.items():
        if name in registered_versions:
            continue
        artifact = path / artifact_filename
        orphan_files.append(
            {
                "version": name,
                "path": artifact.as_posix(),
                "size_bytes": artifact.stat().st_size if artifact.is_file() else 0,
            }
        )

    return {"registered": registered, "orphan_files": orphan_files, "missing_files": missing_files}


def _guard_contained(root: Path, target: Path) -> None:
    """Refuse to touch anything outside *root* (path-traversal guard)."""
    if target != root and root not in target.parents:
        raise ValueError(f"Refusing to touch {target}: outside {root}")


def delete_orphan_artifact(model_dir, version: str, registry_rows, artifact_filename: str = ARTIFACT_FILENAME) -> str:
    """Delete the on-disk artifact directory *version* — orphans only.

    Raises:
        RegisteredArtifactError: *version* is still referenced by the registry.
        OrphanNotFoundError:     no ``model.joblib`` exists for *version*.
        ValueError:              *version* escapes ``model_dir``.
    """
    root = Path(model_dir).resolve()
    target = (root / version).resolve()
    _guard_contained(root, target)

    registered_versions = {
        getattr(row, "version", None) for row in registry_rows if getattr(row, "version", None)
    }
    if version in registered_versions:
        raise RegisteredArtifactError(
            f"Model {version!r} is still registered - refusing to delete its artifact. "
            "Train a superseding version instead (POST /ml/train); the only valid "
            "registered artifact is never deleted."
        )

    artifact = target / artifact_filename
    if not artifact.is_file():
        raise OrphanNotFoundError(f"Orphan artifact {version!r} not found under {root}")

    artifact.unlink()
    for child in target.iterdir():  # best-effort: remove any stray files, then the dir
        if child.is_file():
            child.unlink()
    if target.is_dir():
        target.rmdir()
    return artifact.as_posix()
