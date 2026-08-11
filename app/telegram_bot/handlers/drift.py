"""Drift monitoring command handlers for Telegram bot."""

from aiogram import Router, F
from aiogram.types import Message
from aiogram.filters import Command, CommandObject
from aiogram.fsm.context import FSMContext

from app.core.config import get_settings
from app.ai.drift import drift_report, DriftNotAvailableError
from app.db.database import SessionLocal
from app.models.ml_model import MLModel
from sqlalchemy import select

router = Router(name="drift")


@router.message(Command("drift"))
async def cmd_drift(message: Message, command: CommandObject) -> None:
    """Check model drift (PSI report)."""
    version = command.args.strip() if command.args else None
    
    await message.answer("🔄 <b>Drift hisoboti tayyorlanmoqda...</b>")
    
    try:
        # Get DB session
        db = SessionLocal()
        try:
            # If no version specified, get latest model
            if not version:
                model = db.scalar(
                    select(MLModel).order_by(MLModel.id.desc())
                )
                if not model:
                    await message.answer("❌ Hech qanday model topilmadi. Avval <code>/retrain</code> buyrug'i bilan model o'qiting.")
                    return
                version = model.version
            
            # Generate drift report
            report = drift_report(db, version=version)
        finally:
            db.close()
        
        # Format response
        psi = report['psi']
        status = report['status']
        
        if status == "good":
            status_emoji = "✅"
            status_text = "Yaxshi"
        elif status == "monitor":
            status_emoji = "🟡"
            status_text = "Kuzatish"
        else:
            status_emoji = "🔴"
            status_text = "Harakat kerak"
        
        bins_text = "\n".join([
            f"  Bin {b['bin']}: train={b['train_pct']:.1%} live={b['live_pct']:.1%} psi={b['psi_contrib']:.4f}"
            for b in report['bins'][:10]  # First 10 bins
        ])
        
        await message.answer(
            f"📊 <b>Drift Hisoboti: {report['version']}</b>\n\n"
            f"{status_emoji} <b>Status:</b> {status_text}\n"
            f"📈 <b>PSI:</b> <code>{psi:.4f}</code>\n"
            f"🤖 <b>Model turi:</b> {report['model_type']}\n"
            f"📅 <b>Training rows:</b> {report['training_rows']:,}\n"
            f"📅 <b>Scored rows:</b> {report['scored_rows']:,}\n"
            f"🕐 <b>Vaqt:</b> {report['scored_at']}\n\n"
            f"<b>Bins (ilk 10):</b>\n<pre>{bins_text}</pre>\n\n"
            f"<i>PSI thresholds: good < 0.1, monitor 0.1-0.25, action ≥ 0.25</i>"
        )
        
    except DriftNotAvailableError as e:
        await message.answer(f"❌ <b>Drift hisoboti mavjud emas:</b>\n<code>{str(e)}</code>")
    except Exception as e:
        await message.answer(f"❌ <b>Xatolik:</b>\n<code>{str(e)}</code>")


@router.message(Command("alerts"))
async def cmd_alerts(message: Message, command: CommandObject) -> None:
    """Show recent drift alerts from the lightweight alert-history store.

    Every ``drift_report`` run appends one bounded snapshot to
    ``ml_models.metrics["drift_history"]``, so this command lists the last ten
    snapshots (version, PSI, status, scored rows, time) without a new table.
    """
    version = command.args.strip() if command.args else None

    db = SessionLocal()
    try:
        if version:
            model = db.scalar(
                select(MLModel).where(MLModel.version == version)
            )
            if model is None:
                await message.answer(
                    f"❌ <code>{version}</code> modeli topilmadi. "
                    "Avval <code>/models</code> buyrug'i bilan versiyani tekshiring."
                )
                return
            models = [model]
        else:
            models = db.scalars(
                select(MLModel).order_by(MLModel.id.desc()).limit(1)
            ).all()
            if not models:
                await message.answer(
                    "❌ Hech qanday model topilmadi. Avval <code>/retrain</code> buyrug'i bilan model o'qiting."
                )
                return
    finally:
        db.close()

    history: list[dict] = []
    for model in models:
        entries = (model.metrics or {}).get("drift_history") or []
        history.extend(entries)
    # Newest first, bounded to the most recent 10 alerts.
    history = sorted(history, key=lambda e: e.get("scored_at", ""), reverse=True)[:10]

    if not history:
        await message.answer(
            "🚨 <b>Drift Alertlar Tarixi</b>\n\n"
            "📭 Hozircha drift hisoboti yozilgan emas.\n\n"
            "Qachon <code>/drift</code> buyrug'i ishga tushsa, natija shu tarixga "
            "qo'shiladi (oxirgi 20 tasi saqlanadi)."
        )
        return

    status_emoji = {"good": "✅", "monitor": "🟡"}.get
    lines = []
    for entry in history:
        emoji = status_emoji(entry.get("status", ""), "🔴")
        lines.append(
            f"{emoji} <code>{entry.get('version', '?')}</code> — PSI "
            f"<code>{entry.get('psi', 0):.4f}</code> ({entry.get('status', '?')}) · "
            f"{entry.get('scored_rows', 0)} ta user · {entry.get('scored_at', '?')}"
        )

    await message.answer(
        "🚨 <b>Drift Alertlar Tarixi</b> (oxirgi 10 ta)\n\n"
        + "\n".join(lines)
        + "\n\n<i>To'liq PSI hisoboti uchun: <code>/drift</code></i>"
    )