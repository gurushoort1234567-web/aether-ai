"""Secret-safe Telegram message delivery for AETHER AI."""
from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from datetime import datetime, timezone


def _timestamp() -> str:
    return datetime.now(timezone.utc).isoformat()


def send_telegram_message(
    message: str,
    token: str | None = None,
    chat_id: str | None = None,
    timeout: int = 12,
) -> dict:
    """Send one plain-text Telegram message without exposing credentials."""
    token = (token if token is not None else
             os.environ.get("TELEGRAM_BOT_TOKEN", "")).strip()
    chat_id = (chat_id if chat_id is not None else
               os.environ.get("TELEGRAM_CHAT_ID", "")).strip()

    if not token or not chat_id:
        return {
            "status": "unavailable",
            "reason": "Telegram credentials are not configured.",
        }

    if not isinstance(message, str) or not message.strip():
        return {"status": "invalid", "reason": "Message cannot be empty."}

    if len(message) > 4096:
        return {
            "status": "invalid",
            "reason": "Telegram messages cannot exceed 4096 characters.",
        }

    payload = json.dumps({
        "chat_id": chat_id,
        "text": message,
    }).encode("utf-8")

    request = urllib.request.Request(
        "https://api.telegram.org/bot" + token + "/sendMessage",
        data=payload,
        headers={
            "Accept": "application/json",
            "Content-Type": "application/json",
            "User-Agent": "AETHER-AI/1.0",
        },
        method="POST",
    )

    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            data = json.loads(response.read(1_000_000).decode("utf-8"))

        if not isinstance(data, dict) or data.get("ok") is not True:
            return {
                "status": "error",
                "reason": "Telegram did not confirm message delivery.",
            }

        result = data.get("result")
        message_id = result.get("message_id") if isinstance(result, dict) else None

        return {
            "status": "ok",
            "message_id": message_id,
            "delivered_at": _timestamp(),
            "source": "Telegram",
        }

    except urllib.error.HTTPError as exc:
        return {
            "status": "error",
            "reason": "Telegram API returned HTTP " + str(exc.code) + ".",
        }
    except (urllib.error.URLError, TimeoutError, OSError,
            json.JSONDecodeError, UnicodeDecodeError) as exc:
        return {
            "status": "error",
            "reason": "Telegram request failed: " + type(exc).__name__,
        }
