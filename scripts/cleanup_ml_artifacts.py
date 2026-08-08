"""Clean up ML artifact drift: orphan and missing model files (Phase 3, Task 4).

The append-only ``ml_models`` registry and the on-disk ``ML_MODEL_DIR`` can
drift apart — e.g. ``ml-v2`` / ``ml-v3`` artifact directories left behind by
training re-runs against a truncated database while ``ml-v1`` is the only
registered model.

Usage (idempotent):

    python scripts/cleanup_ml_artifacts.py            # dry-run: report only
    python scripts/cleanup_ml_artifacts.py --delete   # remove orphan artifacts

Never touches a version that is still registered in ``ml_models`` — the
single valid registered artifact is protected (mirrors the DELETE
/ml/artifacts/{version} API guard in app/api/ml.py).
"""

import argparse
import sys
from pathlib import Path

# Make the project root importable when the script is run directly.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from sqlalchemy import select  # noqa: E402

from app.ai.registry import (  # noqa: E402
    OrphanNotFoundError,
    RegisteredArtifactError,
    delete_orphan_artifact,
    scan_artifacts,
)
from app.core.config import settings  # noqa: E402
from app.db.database import SessionLocal  # noqa: E402
from app.models.ml_model import MLModel  # noqa: E402

_MODEL_DIR = Path(settings.ML_MODEL_DIR)


def _load_registry_rows():
    with SessionLocal() as db:
        return db.scalars(select(MLModel).order_by(MLModel.id)).all()


def _print_report(report: dict) -> None:
    print(f"ML model dir:   {_MODEL_DIR.resolve()}")
    print(f"Registered:     {len(report['registered'])}")
    for row in report["registered"]:
        disk = "on-disk" if row["on_disk"] else "MISSING ON DISK"
        print(f"  - {row['version']:<12} {disk:<16} {row['artifact_path']}")
    print(f"Missing files:  {len(report['missing_files'])}")
    for row in report["missing_files"]:
        print(f"  - {row['version']:<12} {row['artifact_path']}")
    print(f"Orphan files:   {len(report['orphan_files'])}")
    for row in report["orphan_files"]:
        size = f"{row['size_bytes'] / 1024:.1f} KiB" if row["size_bytes"] else "no model.joblib"
        print(f"  - {row['version']:<12} {size:<16} {row['path']}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--delete",
        action="store_true",
        help="Actually remove orphan artifact directories (default: dry-run report).",
    )
    args = parser.parse_args()

    rows = _load_registry_rows()
    report = scan_artifacts(_MODEL_DIR, rows)
    _print_report(report)

    if not args.delete:
        print("\nDry-run: no files changed. Re-run with --delete to remove orphan artifacts.")
        return 0

    if not report["orphan_files"]:
        print("\nNo orphan artifacts to delete. Registry and disk are in sync.")
        return 0

    print("\nDeleting orphan artifacts...")
    for orphan in report["orphan_files"]:
        version = orphan["version"]
        try:
            deleted = delete_orphan_artifact(_MODEL_DIR, version, rows)
            print(f"  - deleted {deleted}")
        except (RegisteredArtifactError, OrphanNotFoundError, ValueError) as exc:
            print(f"  - skipped {version}: {exc}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
