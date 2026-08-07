# TMLScore Telegram Bot Package
"""
Telegram bot for admin monitoring and alerts.
Provides commands for drift monitoring, model management, and system alerts.
"""

from .main import bot, dp, start_bot, stop_bot

__all__ = ["bot", "dp", "start_bot", "stop_bot"]