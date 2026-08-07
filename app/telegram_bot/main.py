"""Telegram bot configuration and core setup."""

from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.fsm.storage.memory import MemoryStorage

from app.core.config import get_settings
from app.telegram_bot.middlewares.admin_only import AdminOnlyMiddleware

settings = get_settings()

# NOTE: `drift_monitor` is imported lazily inside start_bot/stop_bot to avoid
# a circular import (drift_monitor imports `bot` from this module at top level).

# Bot instance
bot = Bot(
    token=settings.TELEGRAM_BOT_TOKEN,
    default=DefaultBotProperties(parse_mode=ParseMode.HTML),
) if settings.TELEGRAM_BOT_TOKEN else None

# Dispatcher with memory storage for FSM
dp = Dispatcher(storage=MemoryStorage())

# Register admin-only middleware for all handlers
if settings.TELEGRAM_ADMIN_CHAT_IDS:
    dp.message.middleware(AdminOnlyMiddleware())
    dp.callback_query.middleware(AdminOnlyMiddleware())


async def start_bot() -> None:
    """Start the bot (polling mode for development)."""
    if not bot:
        print("Telegram bot token not configured. Skipping bot startup.")
        return
    
    # Register handlers
    from app.telegram_bot.handlers import admin, drift, models
    dp.include_router(admin.router)
    dp.include_router(drift.router)
    dp.include_router(models.router)
    
    # Start drift monitoring scheduler
    from app.telegram_bot.services.drift_monitor import start_drift_scheduler
    start_drift_scheduler()
    
    # Start polling
    await dp.start_polling(bot, allowed_updates=dp.resolve_used_update_types())


async def stop_bot() -> None:
    """Stop the bot gracefully."""
    # Stop drift scheduler
    from app.telegram_bot.services.drift_monitor import stop_drift_scheduler
    stop_drift_scheduler()
    
    if bot:
        await bot.session.close()