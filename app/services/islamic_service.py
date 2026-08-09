"""Islamic Finance service — Phase 4 (Shariah-conscious products).

The module owns the /islamic endpoints and the Shariah-awareness snapshot:

- ``get_shariah_status`` combines the pure Shariah rules with the user's own
  data (riba exposure, haram-flagged expense rows, zakat payment record) into a
  transparent 0-100 compliance indicator plus the zakat due/paid/remaining math;
- ``quote_murabaha`` / ``quote_ijara`` are **pure** calculators (no database)
  so they are unit-tested directly; both return full payment schedules;
- ``list_halal_products`` is a static educational catalogue;
- ``create_contract`` / ``list_contracts`` store planning-only records on the
  dedicated ``financing_contracts`` table (no real money is moved).

Every religious concept is deliberately presented as an educational heuristic —
the platform never issues a fatwa or a lending decision.
"""

from datetime import date
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.audit_log import AuditLog
from app.models.financing_contract import FinancingContract
from app.models.user import User
from app.services.audit_service import record_audit
from app.services.shariah_rules import (
    compliance_label,
    compliance_score,
    haram_spend_stats,
    halal_spend_ratio,
    riba_exposure,
)
from app.services.zakat_service import zakat_annual_summary

ZERO = Decimal("0")
IJARA_OWNERSHIP_FEE_PCT = Decimal("0.01")  # 1% final ownership transfer

# --- Phase 5 governance: status machine -----------------------------------
# Allowed transitions by current status. Statuses are explicit strings so the
# rules read directly in code and are enforced with a single lookup.
CONTRACT_TRANSITIONS: dict[str, set[str]] = {
    "draft": {"submitted", "cancelled"},
    "submitted": {"under_review", "cancelled"},
    "under_review": {"approved_sim", "rejected"},
    "approved_sim": set(),
    "rejected": set(),
    "cancelled": set(),
}

# Action names written to the audit trail for each transition.
CONTRACT_ACTIONS: dict[tuple[str, str], str] = {
    ("draft", "submitted"): "contract_submit",
    ("draft", "cancelled"): "contract_cancel",
    ("submitted", "cancelled"): "contract_cancel",
    ("submitted", "under_review"): "contract_under_review",
    ("under_review", "approved_sim"): "contract_approve_sim",
    ("under_review", "rejected"): "contract_reject",
}

CONTRACT_ENTITY_TYPE = "financing_contract"

CONTRACT_STATUSES = tuple(CONTRACT_TRANSITIONS)


def _money(value) -> Decimal:
    return Decimal(str(value)) if value is not None else ZERO


def get_shariah_status(db: Session, user: User, lang: str = "uz") -> dict:
    """Assemble the Shariah-awareness snapshot for the current user."""
    l = lang if lang in ("uz", "ru", "en") else "uz"

    exposed = riba_exposure(user.loans)
    haram = haram_spend_stats(db, user.id)
    ratio = halal_spend_ratio(db, user.id)
    annual = zakat_annual_summary(db, user.id, date.today().year)

    if exposed:
        riba_note = (
            "Faol foizli (riba) kreditlar topildi — halol moliyalashtirishga "
            "o'tishni ko'rib chiqing."
            if l == "uz"
            else (
                "Обнаружены активные процентные кредиты (риба) — рассмотрите "
                "переход на халяльное финансирование."
                if l == "ru"
                else (
                    "Active interest-bearing (riba) loans found — consider "
                    "switching to halal financing."
                )
            )
        )
    else:
        riba_note = (
            "Riba (foiz) bilan bog'liq faol kreditlar topilmadi."
            if l == "uz"
            else (
                "Активных кредитов с рибой не найдено."
                if l == "ru"
                else "No interest-bearing (riba) active loans found."
            )
        )

    score = compliance_score(
        riba_exposure=exposed,
        haram_spend_count=haram["count"],
        zakat_paid_this_year=annual["zakat_paid"] > ZERO,
        nisab_met=annual["nisab_met"],
    )

    note = (
        "Ko'rsatkich foydalanuvchining o'z ma'lumotlaridan shaffof qoidalar "
        "bilan hisoblanadi — diniy hukm (fatvo) emas, ta'limiy ko'rsatkich."
        if l == "uz"
        else (
            "Показатель рассчитывается по прозрачным правилам из данных "
            "пользователя — это образовательный индикатор, а не фетва."
            if l == "ru"
            else (
                "Indicator is computed by transparent rules from the user's "
                "own data — an educational metric, never a religious ruling."
            )
        )
    )

    return {
        "riba_exposure": exposed,
        "riba_note": riba_note,
        "haram_spend_count": haram["count"],
        "haram_spend_total": haram["total"],
        "halal_ratio": ratio,
        "compliance_score": score,
        "compliance_label": compliance_label(score, l),
        "zakat_due": annual["zakat_due"],
        "zakat_paid": annual["zakat_paid"],
        "zakat_remaining": annual["zakat_remaining"],
        "nisab_met": annual["nisab_met"],
        "note": note,
    }

def list_halal_products(lang: str = "uz") -> list[dict]:
    """Static educational catalogue of halal financing products."""
    l = lang if lang in ("uz", "ru", "en") else "uz"

    def _p(name, cat, basis, desc):
        return {
            "code": cat,
            "name": name,
            "category": cat,
            "shariah_basis": basis,
            "description": desc,
            "available": True,
        }

    if l == "ru":
        return [
            _p(
                "Мурабаха (торговое финансирование)",
                "murabaha",
                "Известная стоимость + оговоренная наценка, без процентов",
                "Платёж за товар + фиксированная наценка, выплачивается "
                "равными долями. Банк/платформа покупает актив и продаёт "
                "вам по согласованной цене.",
            ),
            _p(
                "Иджара (лизинг)",
                "ijara",
                "Аренда с переходом права собственности",
                "Регулярная арендная плата за пользование активом + "
                "передача права собственности в конце срока.",
            ),
            _p(
                "Закат (обязательная благотворительность)",
                "zakat",
                "2,5% от чистых активов при нисебе",
                "Годовой платёж для 8 категорий нуждающихся (аснаф). "
                "Платформа помогает рассчитать и отметить оплату.",
            ),
        ]
    if l == "en":
        return [
            _p(
                "Murabaha (cost-plus financing)",
                "murabaha",
                "Known cost + disclosed markup, no interest",
                "The platform buys the asset and sells it to you at an "
                "agreed cost-plus price, paid in fixed installments.",
            ),
            _p(
                "Ijara (lease-to-own)",
                "ijara",
                "Rental + ownership transfer",
                "Regular rental payments for using the asset, with ownership "
                "transferred at the end of the term.",
            ),
            _p(
                "Zakat (obligatory charity)",
                "zakat",
                "2.5% of net assets above nisab",
                "Annual payment for the 8 eligible asnaf categories. The "
                "platform helps calculate and mark it as paid.",
            ),
        ]
    return [
        _p(
            "Murabaha (tannarx + ustama)",
            "murabaha",
            "Ma'lum tannarx + kelishilgan ustama, foizsiz",
            "Platforma aktivni sotib oladi va sizga kelishilgan narxda "
            "sotadi — to'lov teng qismlarda, foizsiz.",
        ),
        _p(
            "Ijara (lizing)",
            "ijara",
            "Ijara + mulk huquqining o'tishi",
            "Aktivdan foydalanish uchun muntazam ijara to'lovi + muddat "
            "oxirida mulk huquqining o'tishi.",
        ),
        _p(
            "Zakot (majburiy xayriya)",
            "zakat",
            "Nisobdan yuqori sof aktivlarning 2.5%",
            "8 toifadagi muhtojlar (asnaf) uchun yillik to'lov. Platforma "
            "hisoblash va to'langan deb belgilashda yordam beradi.",
        ),
    ]

def quote_murabaha(
    asset_value: Decimal,
    markup_pct: Decimal,
    installments: int,
) -> dict:
    """Pure Murabaha quote: cost + disclosed markup in fixed installments."""
    asset = _money(asset_value)
    markup = asset * markup_pct / Decimal("100")
    total = asset + markup
    installment_amount = (total / installments).quantize(Decimal("0.01"))

    schedule = []
    balance = total
    for month in range(1, installments + 1):
        # Last installment absorbs any rounding remainder.
        pay = installment_amount
        if month == installments:
            pay = balance
        balance = (balance - pay).quantize(Decimal("0.01"))
        schedule.append(
            {"month": month, "installment": pay, "balance": balance}
        )

    return {
        "asset_value": asset,
        "markup_pct": markup_pct,
        "markup_amount": markup.quantize(Decimal("0.01")),
        "total_amount": total.quantize(Decimal("0.01")),
        "installments": installments,
        "installment_amount": installment_amount,
        "schedule": schedule,
        "disclaimer": (
            "Murabaha — foizsiz (riba-free) savdo: ustama tannarxga "
            "qo'shiladi va muddat boshida kelishiladi."
        ),
    }


def quote_ijara(
    asset_value: Decimal,
    lease_term_months: int,
    rental_monthly: Decimal,
    ownership_fee_pct: Decimal = IJARA_OWNERSHIP_FEE_PCT,
) -> dict:
    """Pure Ijara quote: rental stream + final ownership transfer fee."""
    asset = _money(asset_value)
    rent = _money(rental_monthly)
    total_rent = (rent * lease_term_months).quantize(Decimal("0.01"))
    ownership_fee = (asset * ownership_fee_pct).quantize(Decimal("0.01"))
    total = total_rent + ownership_fee

    schedule = []
    for month in range(1, lease_term_months + 1):
        fee = ownership_fee if month == lease_term_months else ZERO
        schedule.append(
            {
                "month": month,
                "rental": rent,
                "ownership_fee": fee,
                "total_period": rent + fee,
            }
        )

    return {
        "asset_value": asset,
        "lease_term_months": lease_term_months,
        "rental_monthly": rent,
        "ownership_fee": ownership_fee,
        "total_amount": total,
        "schedule": schedule,
        "disclaimer": (
            "Ijara — lizing asosida: muddat oxirida mulk huquqi o'tadi. "
            "Riba (foiz) mavjud emas."
        ),
    }

def create_contract(db: Session, user: User, payload: dict) -> FinancingContract:
    """Persist a planning-only halal financing contract."""
    product_type = payload["product_type"]
    asset_value = _money(payload["asset_value"])
    advance = _money(payload.get("advance_payment"))
    common = dict(
        user_id=user.id,
        product_type=product_type,
        status="draft",
        asset_name=payload["asset_name"],
        asset_value=asset_value,
        advance_payment=advance,
        start_date=date.today(),
    )
    if product_type == "murabaha":
        quote = quote_murabaha(
            asset_value,
            _money(payload.get("markup_pct")),
            int(payload.get("installments") or 12),
        )
        common.update(
            markup_pct=quote["markup_pct"],
            markup_amount=quote["markup_amount"],
            total_amount=quote["total_amount"],
            installments=quote["installments"],
            installment_amount=quote["installment_amount"],
            remaining_balance=quote["total_amount"] - advance,
        )
    else:
        quote = quote_ijara(
            asset_value,
            int(payload.get("lease_term_months") or 12),
            _money(payload.get("rental_monthly")),
        )
        common.update(
            rental_monthly=quote["rental_monthly"],
            lease_term_months=quote["lease_term_months"],
            total_amount=quote["total_amount"],
            remaining_balance=quote["total_amount"] - advance,
        )
    contract = FinancingContract(**common)
    db.add(contract)
    db.commit()
    db.refresh(contract)
    return contract


def list_contracts(
    db: Session, user_id: int, skip: int = 0, limit: int = 50
) -> tuple[list[FinancingContract], int]:
    """Return (contracts, total) newest-first for the user."""
    total = db.scalar(
        select(func.count())
        .select_from(FinancingContract)
        .where(FinancingContract.user_id == user_id)
    )
    items = list(
        db.scalars(
            select(FinancingContract)
            .where(FinancingContract.user_id == user_id)
            .order_by(FinancingContract.id.desc())
            .offset(skip)
            .limit(limit)
        )
    )
    return items, int(total or 0)


# --- Phase 5 governance: transitions + audit ---------------------------------


class ContractTransitionError(ValueError):
    """Raised when a status transition is not allowed by the state machine."""


def get_contract(db: Session, contract_id: int) -> FinancingContract | None:
    """Return one contract by id (None when it does not exist)."""
    return db.get(FinancingContract, contract_id)


def _ensure_owner(contract: FinancingContract, user: User) -> None:
    """Guard: user actions are only allowed on the user's own contracts."""
    if contract.user_id != user.id:
        raise PermissionError("Not the owner of this contract")


def contract_to_dict(c: FinancingContract) -> dict:
    """Serialize a contract for FinancingContractRead."""
    return {
        "id": c.id,
        "product_type": c.product_type,
        "status": c.status,
        "asset_name": c.asset_name,
        "asset_value": c.asset_value,
        "markup_pct": c.markup_pct,
        "markup_amount": c.markup_amount,
        "total_amount": c.total_amount,
        "installments": c.installments,
        "installment_amount": c.installment_amount,
        "rental_monthly": c.rental_monthly,
        "lease_term_months": c.lease_term_months,
        "advance_payment": c.advance_payment,
        "remaining_balance": c.remaining_balance,
        "start_date": c.start_date,
        "created_at": c.created_at,
        "updated_at": c.updated_at,
        "reviewer_id": c.reviewer_id,
        "review_note": c.review_note,
    }


def _transition_contract(
    db: Session,
    contract: FinancingContract,
    *,
    actor: User,
    to_status: str,
    action: str,
    note: str | None = None,
    is_review: bool = False,
) -> FinancingContract:
    """Validate + apply one status transition and append the audit row.

    Every transition writes an immutable ``audit_logs`` row
    (entity_type='financing_contract') with contract_id, from_status, to_status
    and the optional note, so the workflow always answers "who did what, when".
    """
    if contract.status not in CONTRACT_TRANSITIONS:
        raise ContractTransitionError(f"Unknown contract status: {contract.status!r}")
    allowed = CONTRACT_TRANSITIONS[contract.status]
    if to_status not in allowed:
        raise ContractTransitionError(
            f"Illegal transition: {contract.status!r} -> {to_status!r}"
        )
    from_status = contract.status
    contract.status = to_status
    if is_review:
        contract.reviewer_id = actor.id
        contract.review_note = note
    # updated_at is refreshed by the ORM (onupdate=func.now()).
    db.add(contract)
    db.commit()
    db.refresh(contract)
    record_audit(
        db,
        action,
        user_id=actor.id,
        entity_type=CONTRACT_ENTITY_TYPE,
        entity_id=contract.id,
        details={
            "contract_id": contract.id,
            "from_status": from_status,
            "to_status": to_status,
            "note": note,
        },
    )
    return contract

def submit_contract(
    db: Session, contract: FinancingContract, user: User
) -> FinancingContract:
    """User submits their own draft for internal review (draft -> submitted)."""
    _ensure_owner(contract, user)
    return _transition_contract(
        db,
        contract,
        actor=user,
        to_status="submitted",
        action=CONTRACT_ACTIONS[("draft", "submitted")],
    )


def cancel_contract(
    db: Session, contract: FinancingContract, user: User
) -> FinancingContract:
    """User cancels their own draft/submitted contract (-> cancelled)."""
    _ensure_owner(contract, user)
    if contract.status not in ("draft", "submitted"):
        raise ContractTransitionError(
            "Only draft/submitted contracts can be cancelled "
            f"(current status: {contract.status!r})"
        )
    return _transition_contract(
        db,
        contract,
        actor=user,
        to_status="cancelled",
        action=CONTRACT_ACTIONS[(contract.status, "cancelled")],
    )


def admin_transition_contract(
    db: Session,
    contract: FinancingContract,
    reviewer: User,
    action: str,
    note: str | None = None,
) -> FinancingContract:
    """Admin review decision: under_review | approved_sim | rejected.

    Only an admin may drive the review; ``rejected`` requires a note. The whole
    workflow is simulated product governance — it never approves real funding.
    """
    if reviewer.role != "admin":
        raise PermissionError("Only admins can review financing contracts")
    targets = {
        "under_review": ("submitted", "under_review"),
        "approved_sim": ("under_review", "approved_sim"),
        "rejected": ("under_review", "rejected"),
    }
    if action not in targets:
        raise ContractTransitionError(f"Unknown admin action: {action!r}")
    from_required, to_status = targets[action]
    if contract.status != from_required:
        raise ContractTransitionError(
            f"{action} requires status {from_required!r} "
            f"(current status: {contract.status!r})"
        )
    if action == "rejected" and not (note or "").strip():
        raise ContractTransitionError("Rejection requires a review note")
    return _transition_contract(
        db,
        contract,
        actor=reviewer,
        to_status=to_status,
        action=CONTRACT_ACTIONS[(from_required, to_status)],
        note=note,
        is_review=True,
    )


def list_contract_history(db: Session, contract_id: int) -> list[AuditLog]:
    """Return the immutable audit trail for one contract (newest first)."""
    return list(
        db.scalars(
            select(AuditLog)
            .where(
                AuditLog.entity_type == CONTRACT_ENTITY_TYPE,
                AuditLog.entity_id == contract_id,
            )
            .order_by(AuditLog.id.desc())
        )
    )


def list_all_contracts(
    db: Session,
    status: str | None = None,
    skip: int = 0,
    limit: int = 50,
) -> tuple[list[FinancingContract], int]:
    """Return (contracts, total) across all users — the admin review queue."""
    count_stmt = select(func.count()).select_from(FinancingContract)
    query = select(FinancingContract)
    if status:
        if status not in CONTRACT_STATUSES:
            raise ContractTransitionError(f"Unknown contract status: {status!r}")
        count_stmt = count_stmt.where(FinancingContract.status == status)
        query = query.where(FinancingContract.status == status)
    total = db.scalar(count_stmt)
    items = list(
        db.scalars(
            query.order_by(FinancingContract.id.desc()).offset(skip).limit(limit)
        )
    )
    return items, int(total or 0)

