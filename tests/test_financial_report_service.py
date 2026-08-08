"""Unit tests for the financial-report composition (pure parts, no database).

``compose_report_sections`` is pure: the tests feed synthetic sections straight
in and assert the outer contract every consumer relies on — every section is
present, the report explicitly says it is not a bureau report / not an
approval, financing readiness is always marked as an estimate, and every
section carries a ``data_sources`` marker from the fixed vocabulary
(USER_PROVIDED | IMPORTED | CALCULATED | MODEL_DERIVED).
"""

from datetime import datetime

from app.services.financial_report_service import (
    REPORT_DISCLAIMER,
    compose_report_sections,
)


def _section_payload() -> dict:
    """Minimal but valid sections (the composers are tested end-to-end by the
    PostgreSQL-backed integration module; here we test composition only)."""
    return {
        "profile": {"first_name": "A", "last_name": "B", "source": "USER_PROVIDED"},
        "cashflow": {"income_3m": 0, "source": "CALCULATED"},
        "savings": {"total_saved": 0, "source": "USER_PROVIDED"},
        "debt": {"total_payable": 0, "source": "USER_PROVIDED"},
        "score": {"present": False, "source": "MODEL_DERIVED"},
        "health": {"overall": {}, "pillars": [], "source": "CALCULATED"},
        "recommendations": {"total": 0, "items": [], "source": "MODEL_DERIVED"},
        "financing_readiness": {
            "is_estimate": True,
            "disclaimer": "estimate",
            "source": "CALCULATED",
        },
        "ml": {"present": False, "source": "MODEL_DERIVED"},
    }


def test_report_contains_all_sections_and_disclaimer():
    report = compose_report_sections(**_section_payload(), lang="uz")
    for key in (
        "generated_at",
        "lang",
        "disclaimer",
        "profile",
        "cashflow",
        "savings",
        "debt",
        "score",
        "health",
        "recommendations",
        "financing_readiness",
        "ml",
        "data_sources",
    ):
        assert key in report
    assert isinstance(report["generated_at"], datetime)
    assert "kredit byurosi" in report["disclaimer"]


def test_every_section_has_a_data_source_marker():
    report = compose_report_sections(**_section_payload(), lang="en")
    allowed = {"USER_PROVIDED", "IMPORTED", "CALCULATED", "MODEL_DERIVED"}
    assert set(report["data_sources"].values()) <= allowed
    assert report["data_sources"]["score"] == "MODEL_DERIVED"
    assert report["data_sources"]["cashflow"] == "CALCULATED"
    assert report["data_sources"]["profile"] == "USER_PROVIDED"
    assert report["data_sources"]["financing_readiness"] == "CALCULATED"


def test_financing_readiness_is_always_marked_as_estimate():
    report = compose_report_sections(**_section_payload(), lang="ru")
    # The is_estimate flag is set by _compose_financing_readiness; composition
    # must never turn it off. (The localized disclaimer itself is produced by
    # the DB-bound composer and is exercised by the integration module.)
    assert report["financing_readiness"]["is_estimate"] is True


def test_unknown_lang_falls_back_to_uz():
    report = compose_report_sections(**_section_payload(), lang="fr")
    assert report["lang"] == "uz"
    assert report["disclaimer"] == REPORT_DISCLAIMER["uz"]
