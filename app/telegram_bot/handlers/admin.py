"""Admin command handlers for Telegram bot."""

from aiogram import Router, F
from aiogram.types import Message
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext

from app.core.config import get_settings

router = Router(name="admin")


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
    """System statistics."""
    # TODO: Implement actual stats from DB
    await message.answer(
        "📈 <b>Tizim statistikasi</b>\n\n"
        "⚠️ <i>Hozircha implementatsiya qilinmagan.</i>\n\n"
        "Kelajakda quyidagilar ko'rsatiladi:\n"
        "• Foydalanuvchilar soni\n"
        "• Tranzaksiyalar soni\n"
        "• O'qitilgan modelllar soni\n"
        "• Bugungi predictlar soni\n"
        "• Drift holati (good/monitor/action)"
    )