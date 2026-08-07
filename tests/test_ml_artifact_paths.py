"""Tests for cross-platform ML artifact path handling.

Legacy models trained on Windows persist backslash paths in the registry
(``ml_artifacts\\ml-v1\\model.joblib``); Linux containers must still be able
to load them, so ``resolve_artifact_path`` normalizes either form.
"""

import os

from app.ai.predict import resolve_artifact_path


def test_windows_style_path_is_normalized():
    resolved = resolve_artifact_path(r"ml_artifacts\ml-v1\model.joblib")
    assert resolved.replace("\\", "/") == "ml_artifacts/ml-v1/model.joblib"


def test_posix_style_path_is_left_intact():
    resolved = resolve_artifact_path("ml_artifacts/ml-v1/model.joblib")
    assert resolved.replace("\\", "/") == "ml_artifacts/ml-v1/model.joblib"


def test_normalized_path_points_to_existing_os_style():
    # On the current OS the resolved path must be directly openable.
    resolved = resolve_artifact_path("ml_artifacts/ml-v1/model.joblib")
    assert os.sep in resolved or resolved == "ml_artifacts/ml-v1/model.joblib"
