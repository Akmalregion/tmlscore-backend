"""Drift monitoring service for scheduled PSI checks."""

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.interval import IntervalTrigger
from sqlalchemy import select

from app.core.config import get_settings
from app.ai.drift import drift_report, DriftNotAvailableError
from app.db.database import get_db_context
from app.models.ml_model import MLModel
from app.telegram_bot.main import bot

settings = get_settings()

scheduler = AsyncIOScheduler()


async def check_all_models_drift() -> None:
    """Check drift for all active models and send alerts if needed."""
    if not bot or not settings.TELEGRAM_ADMIN_CHAT_IDS:
        return  # Bot not configured
    
    try:
        async with get_db_context() as db:
            models = await db.scalars(
                select(MLModel).order_by(MLModel.id.desc())
            )
            models = models.all()
        
        if not models:
            return
        
        for model in models:
            try:
                async with get_db_context() as db:
                    report = drift_report(db, version=model.version)
                await process_drift_report(model.version, model.model_type, report)
            except DriftNotAvailableError:
                continue  # Skip models without drift data
            except Exception as e:
                # Log error but continue with other models
                print(f"Drift check error for {model.version}: {e}")
                
    except Exception as e:
        print(f"Drift monitoring error: {e}")


async def process_drift_report(version: str, model_type: str, report: dict) -> None:
    """Process drift report and send alerts based on thresholds."""
    psi = report['psi']
    status = report['status']
    
    action_threshold = settings.DRIFT_PSI_ACTION_THRESHOLD
    monitor_threshold = settings.DRIFT_PSI_MONITOR_THRESHOLD
    
    # Determine if we should alert
    should_alert = False
    alert_emoji = ""
    alert_level = ""
    
    if status == "action" and psi >= action_threshold:
        should_alert = True
        alert_emoji = "🔴"
        alert_level = "ACTION REQUIRED"
    elif status == "monitor" and psi >= monitor_threshold:
        should_alert = True
        alert_emoji = "🟡"
        alert_level = "MONITOR"
    
    if should_alert:
        message = (
            f"{alert_emoji} <b>DRIFT ALERT: {alert_level}</b>\n\n"
            f"🤖 <b>Model:</b> {version} ({model_type})\n"
            f"📈 <b>PSI:</b> <code>{psi:.4f}</code>\n"
            f"📊 <b>Status:</b> {status}\n"
            f"📅 <b>Training rows:</b> {report['training_rows']:,}\n"
            f"📅 <b>Scored rows:</b> {report['scored_rows']:,}\n"
            f"🕐 <b>Vaqt:</b> {report['scored_at']}\n\n"
            f"<b>Tavsiya:</b> "
        )
        
        if status == "action":
            message += "Modelni qayta o'qiting (<code>/retrain</code>)."
        else:
            message += "Modelni kuzatib boring, yaqin orada qayta o'qitish kerak bo'lishi mumkin."
        
        # Send to all admin chat IDs
        for chat_id in settings.TELEGRAM_ADMIN_CHAT_IDS:
            try:
                await bot.send_message(chat_id, message)
            except Exception as e:
                print(f"Failed to send drift alert to {chat_id}: {e}")


def start_drift_scheduler() -> None:
    """Start the drift monitoring scheduler."""
    interval_hours = settings.DRIFT_CHECK_INTERVAL_HOURS
    
    scheduler.add_job(
        check_all_models_drift,
        trigger=IntervalTrigger(hours=interval_hours),
        id="drift_check",
        name=f"Model drift check (every {interval_hours}h)",
        replace_existing=True,
        max_instances=1,
    )
    
    scheduler.start()
    print(f"Drift scheduler started: check every {interval_hours} hours")


def stop_drift_scheduler() -> None:
    """Stop the drift monitoring scheduler."""
    scheduler.shutdown(wait=False)
    print("Drift scheduler stopped")