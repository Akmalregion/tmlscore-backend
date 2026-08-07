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
async def cmd_alerts(message: Message) -> None:
    """Show recent drift alerts."""
    # TODO: Implement alert history from DB
    await message.answer(
        "🚨 <b>Drift Alertlar Tarixi</b>\n\n"
        "⚠️ <i>Hozircha implementatsiya qilinmagan.</i>\n\n"
        "Kelajakda quyidagilar ko'rsatiladi:\n"
        "• Oxirgi 10 ta drift alert\n"
        "• Har birida: version, PSI, status, vaqt\n"
        "• Filtrlash imkoniyati (version, status, sana)"
    )