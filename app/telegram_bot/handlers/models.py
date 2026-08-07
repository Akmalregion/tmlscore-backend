"""Model management command handlers for Telegram bot."""

from aiogram import Router, F
from aiogram.types import Message, InlineKeyboardMarkup, InlineKeyboardButton, CallbackQuery
from aiogram.filters import Command, CommandObject
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup

from app.core.config import get_settings
from app.db.database import SessionLocal
from app.models.ml_model import MLModel
from app.ai.train import run_training, TrainingNotEnoughDataError, TrainingError
from sqlalchemy import select

router = Router(name="models")


class RetrainState(StatesGroup):
    waiting_model_type = State()


MODEL_TYPES = ["lightgbm", "xgboost", "catboost", "gradient_boosting", "scorecard_lr"]


def get_model_keyboard() -> InlineKeyboardMarkup:
    """Keyboard for model type selection."""
    buttons = [
        [InlineKeyboardButton(text=mt, callback_data=f"retrain:{mt}")]
        for mt in MODEL_TYPES
    ]
    return InlineKeyboardMarkup(inline_keyboard=buttons)


@router.message(Command("models"))
async def cmd_models(message: Message) -> None:
    """List all registered models."""
    db = SessionLocal()
    try:
        models = db.scalars(
            select(MLModel).order_by(MLModel.id.desc())
        ).all()
    finally:
        db.close()
    
    if not models:
        await message.answer(
            "📭 <b>Hech qanday model topilmadi.</b>\n\n"
            "Yangi model o'qitish uchun <code>/retrain</code> buyrug'idan foydalang."
        )
        return
    
    lines = ["🤖 <b>Ro'yxatdan o'tgan modelllar:</b>\n"]
    for i, model in enumerate(models, 1):
        metrics = model.metrics or {}
        ks = metrics.get('ks_statistic', 'N/A')
        auc = metrics.get('roc_auc', 'N/A')
        
        ks_str = f"{ks:.4f}" if isinstance(ks, (int, float)) else str(ks)
        auc_str = f"{auc:.4f}" if isinstance(auc, (int, float)) else str(auc)
        
        lines.append(
            f"{i}. <b>{model.version}</b> ({model.model_type})\n"
            f"   📅 {model.trained_at.strftime('%Y-%m-%d %H:%M') if model.trained_at else 'N/A'}\n"
            f"   📊 KS: {ks_str} | AUC: {auc_str} | Rows: {model.training_rows:,}"
        )
    
    await message.answer("\n\n".join(lines))


@router.message(Command("retrain"))
async def cmd_retrain(message: Message, command: CommandObject, state: FSMContext) -> None:
    """Start model retraining."""
    model_type = command.args.strip() if command.args else None
    
    if model_type:
        if model_type not in MODEL_TYPES:
            await message.answer(
                f"❌ <b>Noto'g'ri model turi:</b> <code>{model_type}</code>\n\n"
                f"Mavjud tiplar: {', '.join(f'<code>{mt}</code>' for mt in MODEL_TYPES)}"
            )
            return
        await start_training(message, model_type)
    else:
        await message.answer(
            "🤖 <b>Model turini tanlang:</b>",
            reply_markup=get_model_keyboard()
        )
        await state.set_state(RetrainState.waiting_model_type)


@router.callback_query(F.data.startswith("retrain:"), RetrainState.waiting_model_type)
async def callback_retrain_type(callback: CallbackQuery, state: FSMContext) -> None:
    """Handle model type selection from inline keyboard."""
    model_type = callback.data.split(":", 1)[1]
    await callback.message.edit_text(f"🤖 <b>Tanlangan model:</b> <code>{model_type}</code>\n\n⏳ O'qitish boshlandi...")
    await state.clear()
    await start_training(callback.message, model_type)


async def start_training(message: Message, model_type: str) -> None:
    """Run model training and report result."""
    await message.answer(f"⏳ <b>Model o'qitilmoqda:</b> <code>{model_type}</code>\n\nBu bir necha daqiqa vaqtingizni olishi mumkin...")
    
    try:
        db = SessionLocal()
        try:
            result = run_training(db, model_type=model_type)
        finally:
            db.close()
        
        metrics = result.metrics
        ks = metrics.get('ks_statistic', 'N/A')
        auc = metrics.get('roc_auc', 'N/A')
        
        ks_str = f"{ks:.4f}" if isinstance(ks, (int, float)) else str(ks)
        auc_str = f"{auc:.4f}" if isinstance(auc, (int, float)) else str(auc)
        
        await message.answer(
            f"✅ <b>Model muvaffaqiyatli o'qitildi!</b>\n\n"
            f"📦 <b>Versiya:</b> {result.version}\n"
            f"🤖 <b>Turi:</b> {result.model_type}\n"
            f"📊 <b>KS:</b> {ks_str}\n"
            f"📈 <b>AUC:</b> {auc_str}\n"
            f"📝 <b>Training rows:</b> {result.training_rows:,}\n"
            f"🎯 <b>Features:</b> {len(result.features)} ta\n"
            f"🕐 <b>Vaqt:</b> {result.trained_at.strftime('%Y-%m-%d %H:%M') if result.trained_at else 'N/A'}"
        )
        
    except TrainingNotEnoughDataError as e:
        await message.answer(
            f"❌ <b>Ma'lumot yetarli emas:</b>\n<code>{str(e)}</code>\n\n"
            f"Ilova ma'lumotlarini to'ldirish uchun <code>seed_demo.py</code> ishga tushiring."
        )
    except TrainingError as e:
        await message.answer(f"❌ <b>O'qitish xatosi:</b>\n<code>{str(e)}</code>")
    except Exception as e:
        await message.answer(f"❌ <b>Kutilmagan xatolik:</b>\n<code>{str(e)}</code>")