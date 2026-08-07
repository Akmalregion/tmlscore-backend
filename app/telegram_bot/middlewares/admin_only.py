"""Middleware for Telegram bot admin authorization."""

from aiogram import BaseMiddleware
from aiogram.types import Message, CallbackQuery
from typing import Callable, Awaitable, Dict, Any

from app.core.config import get_settings


class AdminOnlyMiddleware(BaseMiddleware):
    """Middleware that restricts access to admin users only."""
    
    def __init__(self):
        super().__init__()
        self.admin_ids = set(get_settings().TELEGRAM_ADMIN_CHAT_IDS)
    
    async def __call__(
        self,
        handler: Callable[[Message, Dict[str, Any]], Awaitable[Any]],
        event: Message | CallbackQuery,
        data: Dict[str, Any]
    ) -> Any:
        user_id = event.from_user.id if event.from_user else None
        
        if user_id not in self.admin_ids:
            if isinstance(event, Message):
                await event.answer(
                    "🚫 <b>Ruxsat yo'q</b>\n\n"
                    "Bu bot faqat TMLScore administratorlari uchun mo'ljallangan.\n"
                    "Agar siz admin bo'lsangiz, sozlamalarda <code>TELEGRAM_ADMIN_CHAT_IDS</code> ga IDingizni qo'shing."
                )
            elif isinstance(event, CallbackQuery):
                await event.answer("🚫 Ruxsat yo'q", show_alert=True)
            return
        
        return await handler(event, data)