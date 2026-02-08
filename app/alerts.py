import json
import logging
import smtplib
from email.mime.text import MIMEText

import httpx

from app.config import settings
from app.models import AlertChannel, Monitor

logger = logging.getLogger(__name__)


async def send_email_alert(to_email: str, monitor: Monitor, status: str, error: str | None):
    subject = f"[StatusPing] {monitor.name} is {status.upper()}"
    body = f"Monitor: {monitor.name}\nStatus: {status}\nURL: {monitor.url or monitor.host}\n"
    if error:
        body += f"Error: {error}\n"
    msg = MIMEText(body)
    msg["Subject"] = subject
    msg["From"] = settings.SMTP_FROM
    msg["To"] = to_email
    try:
        with smtplib.SMTP(settings.SMTP_HOST, settings.SMTP_PORT) as server:
            server.starttls()
            server.login(settings.SMTP_USER, settings.SMTP_PASSWORD)
            server.send_message(msg)
        logger.info(f"Email alert sent to {to_email}")
    except Exception as e:
        logger.error(f"Email alert failed: {e}")


async def send_telegram_alert(chat_id: str, monitor: Monitor, status: str, error: str | None):
    icon = "\u2705" if status == "up" else "\u274c" if status == "down" else "\u26a0\ufe0f"
    text = f"{icon} *{monitor.name}* is *{status.upper()}*\n"
    if monitor.url:
        text += f"URL: {monitor.url}\n"
    if error:
        text += f"Error: {error}\n"
    try:
        async with httpx.AsyncClient() as client:
            await client.post(
                f"https://api.telegram.org/bot{settings.TELEGRAM_BOT_TOKEN}/sendMessage",
                json={"chat_id": chat_id, "text": text, "parse_mode": "Markdown"},
            )
        logger.info(f"Telegram alert sent to {chat_id}")
    except Exception as e:
        logger.error(f"Telegram alert failed: {e}")


async def send_webhook_alert(url: str, monitor: Monitor, status: str, error: str | None):
    payload = {
        "monitor": monitor.name,
        "status": status,
        "url": monitor.url or f"{monitor.host}:{monitor.port}",
        "error": error,
    }
    try:
        async with httpx.AsyncClient() as client:
            await client.post(url, json=payload, timeout=10)
        logger.info(f"Webhook alert sent to {url}")
    except Exception as e:
        logger.error(f"Webhook alert failed: {e}")


async def dispatch_alert(channel: AlertChannel, monitor: Monitor, status: str, error: str | None):
    config = json.loads(channel.config_json)
    if channel.channel_type == "email":
        await send_email_alert(config.get("email", ""), monitor, status, error)
    elif channel.channel_type == "telegram":
        await send_telegram_alert(config.get("chat_id", ""), monitor, status, error)
    elif channel.channel_type == "webhook":
        await send_webhook_alert(config.get("url", ""), monitor, status, error)
