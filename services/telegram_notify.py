"""One-shot Telegram messages. This module does not poll for updates."""

import logging

import httpx

log = logging.getLogger(__name__)


def notify_pending_request(
    *,
    bot_token: str,
    admin_id: int,
    telegram_id: int,
    display_name: str | None,
    username: str | None,
) -> None:
    if not bot_token or not admin_id:
        log.warning("Pending account stored; admin notification skipped because bot credentials are missing")
        return
    lines = ["Новая заявка на VPN."]
    if display_name:
        lines.append(f"Имя: {display_name}")
    if username:
        lines.append(f"Username: @{username.lstrip('@')}")
    lines.append(f"Telegram ID: {telegram_id}")
    payload = {
        "chat_id": admin_id,
        "text": "\n".join(lines),
        "reply_markup": {
            "inline_keyboard": [[{"text": "Принять", "callback_data": f"approve:{telegram_id}"}]]
        },
    }
    try:
        response = httpx.post(
            f"https://api.telegram.org/bot{bot_token}/sendMessage",
            json=payload,
            timeout=10,
        )
        response.raise_for_status()
    except httpx.HTTPError:
        log.warning("Failed to notify admin about a pending account", exc_info=True)
