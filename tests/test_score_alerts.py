"""Unit tests for the score-change alert (P0 #4) logic.

``score_change_alert`` is the pure decision used by the credit-score
recalculation: it decides whether a change is worth an in-app notification.
"""

from app.services.credit_score_service import SCORE_ALERT_THRESHOLD, score_change_alert


def test_noise_level_change_returns_none():
    # A 3-point move is below the 5-point threshold → no alert.
    assert score_change_alert(650, 653) is None
    assert score_change_alert(650, 647) is None
    assert score_change_alert(650, 650) is None


def test_positive_change_fires_alert():
    alert = score_change_alert(650, 680)
    assert alert is not None
    alert_type, title, body = alert
    assert alert_type == "score"
    assert "oshdi" in title
    assert "650" in body and "680" in body


def test_negative_change_fires_alert():
    alert = score_change_alert(680, 650)
    assert alert is not None
    alert_type, title, body = alert
    assert alert_type == "score"
    assert "pasaydi" in title
    assert "680" in body and "650" in body


def test_exactly_threshold_fires_alert():
    assert score_change_alert(650, 655) is not None
    assert score_change_alert(655, 650) is not None
    assert SCORE_ALERT_THRESHOLD == 5


def test_custom_threshold_respected():
    # A move below a custom threshold is skipped; at/above it fires.
    assert score_change_alert(650, 659, threshold=10) is None
    assert score_change_alert(650, 660, threshold=10) is not None
