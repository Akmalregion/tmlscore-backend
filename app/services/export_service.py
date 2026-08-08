"""Export service (P2 #15): CSV downloads and a printable HTML score report.

CSV exports use the stdlib ``csv`` writer and prefix a UTF-8 BOM so Excel
opens them with correct characters. The HTML report is a self-contained,
print-friendly document (browser "Save as PDF" gives the PDF export without
adding a heavy PDF dependency).
"""

import csv
import html
import io
from datetime import datetime

from sqlalchemy.orm import Session

from app.models.transaction import Transaction
from app.models.user import User
from app.repositories.transaction_repository import TransactionRepository
from app.services.budget_service import budget_summary, list_budgets_with_progress
from app.services.credit_score_service import (
    build_factor_breakdown,
    compute_metrics,
    get_latest,
    list_history,
)

# Upper bound for full-history exports (avoids unbounded memory in one query).
EXPORT_LIMIT = 100_000

# ---------------------------------------------------------------------------
# CSV exports
# ---------------------------------------------------------------------------


def _csv_text(headers: list[str], rows: list[list[object]]) -> str:
    """Render a CSV document with a UTF-8 BOM (Excel-friendly)."""
    buffer = io.StringIO()
    writer = csv.writer(buffer, lineterminator="\n")
    writer.writerow(headers)
    writer.writerows(rows)
    return "\ufeff" + buffer.getvalue()


def transactions_to_csv(transactions: list[Transaction]) -> str:
    """Render the user's transactions as a CSV document."""
    rows = []
    for txn in transactions:
        category_name = (
            txn.category_ref.name if txn.category_ref is not None else txn.category
        )
        card_label = txn.card.last4 if txn.card is not None else ""
        rows.append(
            [
                txn.id,
                txn.transaction_date,
                txn.transaction_type,
                txn.amount,
                txn.currency,
                txn.merchant_name or "",
                category_name or "",
                card_label,
                txn.description or "",
                txn.source,
            ]
        )
    return _csv_text(
        [
            "id",
            "sana",
            "turi",
            "summa",
            "valyuta",
            "merchant",
            "kategoriya",
            "karta_last4",
            "izoh",
            "manba",
        ],
        rows,
    )


# ---------------------------------------------------------------------------
# Printable HTML report
# ---------------------------------------------------------------------------


def _fmt_money(value) -> str:
    """Format a Decimal as a thousands-separated integer string."""
    try:
        return f"{int(round(float(value))):,}".replace(",", " ")
    except (TypeError, ValueError):
        return "0"


def _fmt_datetime(value) -> str:
    """Format a datetime for the report."""
    if value is None:
        return ""
    if isinstance(value, str):
        return value
    return value.strftime("%d.%m.%Y %H:%M")


def build_score_report_html(db: Session, user: User) -> str:
    """Build a printable HTML score report for the user.

    Contains the current score + explanation, factor breakdown, budget
    overview and the latest transactions. Self-contained inline CSS, so it can
    be saved as PDF directly from the browser.
    """
    snapshot = get_latest(db, user.id)
    score = snapshot.score if snapshot is not None else None
    risk = snapshot.risk_level if snapshot is not None else None
    model_version = snapshot.model_version if snapshot is not None else None
    explanation_points = (
        (snapshot.explanation or "").splitlines() if snapshot else []
    )

    breakdown = build_factor_breakdown(compute_metrics(db, user))
    budget_rows = list_budgets_with_progress(db, user.id)
    budget_totals = budget_summary(db, user.id)

    transactions = TransactionRepository(db).list_for_user(
        user.id, skip=0, limit=15
    )

    user_name = html.escape(f"{user.first_name} {user.last_name}")
    generated_at = html.escape(datetime.now().strftime("%d.%m.%Y %H:%M"))

    parts: list[str] = []
    parts.append(f"""<!DOCTYPE html>
<html lang="uz">
<head>
<meta charset="utf-8">
<title>TMLScore — Kredit hisoboti</title>
<style>
  body {{ font-family: 'Segoe UI', Arial, sans-serif; color: #0f172a; margin: 32px; }}
  h1 {{ font-size: 22px; margin: 0 0 4px; }}
  .muted {{ color: #64748b; font-size: 13px; }}
  .score-box {{ border: 2px solid #6366f1; border-radius: 12px; padding: 18px 22px;
               margin: 18px 0; display: inline-block; min-width: 240px; }}
  .score-box .num {{ font-size: 40px; font-weight: 700; color: #6366f1; }}
  .score-box .risk {{ font-size: 14px; color: #334155; }}
  table {{ border-collapse: collapse; width: 100%; margin: 10px 0 22px; font-size: 13px; }}
  th, td {{ border: 1px solid #cbd5e1; padding: 6px 10px; text-align: left; }}
  th {{ background: #f1f5f9; }}
  h2 {{ font-size: 16px; margin: 22px 0 4px; color: #334155; }}
  ul {{ margin: 6px 0 14px; padding-left: 20px; }}
  .footer {{ margin-top: 26px; border-top: 1px solid #e2e8f0; padding-top: 10px;
            font-size: 11px; color: #94a3b8; }}
</style>
</head>
<body>
  <h1>TMLScore — Kredit hisoboti</h1>
  <div class="muted">Foydalanuvchi: {user_name} &nbsp;·&nbsp; Hisobot: {generated_at}</div>
""")

    if score is None:
        parts.append(
            "<p>Kredit ball hali hisoblanmagan. Ilovada «Ballni yangilash» "
            "tugmasini bosing.</p>"
        )
    else:
        parts.append(
            f"""
  <div class="score-box">
    <div class="num">{score}</div>
    <div class="risk">Xavf darajasi: <b>{html.escape(risk or 'n/a')}</b>
      &nbsp;·&nbsp; Model: {html.escape(model_version or 'n/a')}</div>
  </div>
  <h2>Nega aynan shu ball?</h2>
  <ul>
"""
        )
        for point in explanation_points:
            parts.append(f"    <li>{html.escape(point)}</li>")
        parts.append("  </ul>")

        parts.append("<h2>Faktorlar tahlili</h2>")
        parts.append(
            "<table><tr><th>Faktor</th><th>Baho (0-100)</th>"
            "<th>Holat</th><th>Qo'shgan balli</th></tr>"
        )
        for factor in breakdown["factors"]:
            parts.append(
                f"<tr><td>{html.escape(factor['label'])}</td>"
                f"<td>{factor['subscore']}</td>"
                f"<td>{html.escape(factor['status'])}</td>"
                f"<td>{factor['points_contribution']}</td></tr>"
            )
        parts.append("</table>")

    parts.append("<h2>Byudjetlar (joriy oy)</h2>")
    parts.append(
        f'<div class="muted">Jami: {budget_totals["active_budgets"]} ta faol '
        f'· Sarflangan: {_fmt_money(budget_totals["total_spent"])} so\'m '
        f'· Limit oshgan: {budget_totals["exceeded_count"]} ta</div>'
    )
    if budget_rows:
        parts.append(
            "<table><tr><th>Byudjet</th><th>Limit</th><th>Sarflangan</th>"
            "<th>Foiz</th><th>Holat</th></tr>"
        )
        for row in budget_rows:
            budget = row["budget"]
            parts.append(
                f'<tr><td>{html.escape(row["display_name"])}</td>'
                f"<td>{_fmt_money(budget.monthly_limit)}</td>"
                f'<td>{_fmt_money(row["spent"])}</td>'
                f'<td>{_fmt_money(row["utilisation_pct"])}%</td>'
                f'<td>{html.escape(row["status"])}</td></tr>'
            )
        parts.append("</table>")
    else:
        parts.append('<p class="muted">Byudjetlar hali yaratilmagan.</p>')

    parts.append("<h2>So'nggi tranzaksiyalar</h2>")
    if transactions:
        parts.append(
            "<table><tr><th>Sana</th><th>Turi</th><th>Summa</th>"
            "<th>Merchant</th><th>Kategoriya</th></tr>"
        )
        for txn in transactions:
            category_name = (
                txn.category_ref.name if txn.category_ref is not None else txn.category
            )
            parts.append(
                f"<tr><td>{_fmt_datetime(txn.transaction_date)}</td>"
                f"<td>{html.escape(txn.transaction_type)}</td>"
                f"<td>{_fmt_money(txn.amount)} so'm</td>"
                f"<td>{html.escape(txn.merchant_name or '')}</td>"
                f"<td>{html.escape(category_name or '')}</td></tr>"
            )
        parts.append("</table>")
    else:
        parts.append('<p class="muted">Tranzaksiyalar hali yo\'q.</p>')

    parts.append(
        '<div class="footer">TMLScore · Ushbu hisobot foydalanuvchining '
        "ilova ichidagi ma'lumotlari asosida avtomatik tayyorlandi. "
        "Bashoratlar aniq kafolat emas.</div>"
    )
    parts.append("</body></html>")
    return "".join(parts)


def score_history_to_csv(snapshots) -> str:
    """Render the user's score history as a CSV document (oldest first)."""
    ordered = list(reversed(snapshots))
    rows = [
        [
            item.id,
            item.score_date or "",
            item.score,
            item.risk_level or "",
            item.model_version or "",
            item.calculated_at,
        ]
        for item in ordered
    ]
    return _csv_text(
        ["id", "sana", "ball", "xavf_darajasi", "model_versiyasi", "hisoblangan"],
        rows,
    )
