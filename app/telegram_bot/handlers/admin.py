"""Admin command handlers for Telegram bot."""

from datetime import datetime

from aiogram import Router, F
from aiogram.types import Message
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from sqlalchemy import func, select

from app.core.config import get_settings
from app.db.database import SessionLocal
from app.models.ai_prediction import AIPrediction
from app.models.credit_score import CreditScore
from app.models.ml_model import MLModel
from app.models.transaction import Transaction
from app.models.user import User

router = Router(name="admin")


def _count(model) -> int:
    with SessionLocal() as db:
        return db.scalar(select(func.count()).select_from(model)) or 0


def _today_prediction_count() -> int:
    start = datetime.utcnow().replace(hour=0, minute=0, second=0, microsecond=0)
    with SessionLocal() as db:
        return (
            db.scalar(
                select(func.count())
                .select_from(AIPrediction)
                .where(AIPrediction.created_at >= start)
            )
            or 0
        )


@router.message(Command("start"))
async def cmd_start(message: Message) -> None:
    """Welcome message for admins."""
    await message.answer(
        "🤖 <b>TMLScore Admin Bot</b>\n\n"
        "Assalomu alaykum! Bu bot TMLScore platformasini monitoring qilish uchun.\n\n"
        "<b>Mavjud buyruqlar:</b>\n"
        "📊 <code>/drift</code> — Model drift holatini tekshirish\n"
        "🤖 <code>/models</code> — Ro'yxatdan o'tgan modelllar ro'yxati\n"
        "🔄 <code>/retrain</code> — Modelni qayta o'qitish\n"
        "📈 <code>/stats</code> — Tizim statistikasi\n"
        "❓ <code>/help</code> — Yordam\n\n"
        "Iltimos, buyruqlardan birini tanlang."
    )


@router.message(Command("help"))
async def cmd_help(message: Message) -> None:
    """Help command."""
    await message.answer(
        "📖 <b>Yordam</b>\n\n"
        "<b>Admin buyruqlari:</b>\n"
        "• <code>/drift [version]</code> — PSI drift hisoboti (version yo'q bo'lsa eng so'nggi model)\n"
        "• <code>/models</code> — Barcha modelllar ro'yxati (KS, IV, versiya)\n"
        "• <code>/retrain <model_type></code> — Yangi model o'qitish\n"
        "  Model tiplari: <code>lightgbm</code>, <code>xgboost</code>, <code>catboost</code>, <code>gradient_boosting</code>, <code>scorecard_lr</code>\n"
        "• <code>/stats</code> — Foydalanuvchilar, tranzaksiyalar, predictlar soni\n"
        "• <code>/alerts</code> — Oxirgi drift alertlar\n\n"
        "<b>Misol:</b>\n"
        "<code>/drift ml-v3</code>\n"
        "<code>/retrain scorecard_lr</code>"
    )


@router.message(Command("stats"))
async def cmd_stats(message: Message) -> None:
    """System statistics (Phase 6: real DB counts for closed-beta monitoring)."""
    try:
        users = _count(User)
        transactions = _count(Transaction)
        models = _count(MLModel)
        predictions_today = _today_prediction_count()
        scores = _count(CreditScore)
    except Exception as e:  # noqa: BLE001 - monitoring must never crash the bot
        await message.answer(f"📈 <b>Tizim statistikasi</b>\n\n⚠️ <i>Statistikani o'qib bo'lmadi:</i> {esc(str(e))}")
        return

    await message.answer(
        "📈 <b>Tizim statistikasi (closed beta)</b>\n\n"
        f"👥 <b>Foydalanuvchilar:</b> {users:,}\n"
        f"💳 <b>Tranzaksiyalar:</b> {transactions:,}\n"
        f"🎯 <b>Hisoblangan ballar:</b> {scores:,}\n"
        f"🤖 <b>Modellar:</b> {models}\n"
        f"📅 <b>Bugungi predictlar:</b> {predictions_today:,}\n\n"
        "Kuzatuv: ballar/predictlar o'sishi hisobotdan kutilgandek ekanini tasdiqlaydi."
    )


def esc(text: str) -> str:
    """Escape a few HTML-sensitive characters for aiogram parse_mode=HTML."""
    return (
        str(text)
        .replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
    )