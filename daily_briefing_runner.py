"""Scheduled Punjabi daily briefing runner for AETHER AI."""
from __future__ import annotations

import os
import sys
from datetime import datetime, timedelta, timezone

from api_clients import tavily_search, ProviderError
from telegram_notifier import send_telegram_message


TIMEZONE = timezone(timedelta(hours=5, minutes=30))
DEFAULT_TOPICS = "finance,gaming,technology,important news"
MAX_MESSAGE_LENGTH = 4096


def get_topics() -> list[str]:
    raw = os.environ.get("AETHER_BRIEFING_TOPICS", DEFAULT_TOPICS)
    return [item.strip() for item in raw.split(",") if item.strip()][:5]


def split_message(message: str) -> list[str]:
    """Split text without exceeding Telegram's message length limit."""
    chunks = []
    current = ""

    for paragraph in message.split("\n"):
        while len(paragraph) > MAX_MESSAGE_LENGTH:
            if current:
                chunks.append(current)
                current = ""
            chunks.append(paragraph[:MAX_MESSAGE_LENGTH])
            paragraph = paragraph[MAX_MESSAGE_LENGTH:]

        candidate = current + ("\n" if current else "") + paragraph

        if len(candidate) > MAX_MESSAGE_LENGTH:
            if current:
                chunks.append(current)
            current = paragraph
        else:
            current = candidate

    if current:
        chunks.append(current)

    return chunks or ["AETHER AI Daily Briefing"]


def build_briefing(topics: list[str]) -> str:
    now = datetime.now(TIMEZONE)
    lines = [
        "🌅 AETHER AI — ਰੋਜ਼ਾਨਾ Briefing",
        "📅 " + now.strftime("%d-%m-%Y"),
        "🕖 " + now.strftime("%I:%M %p") + " IST",
        "",
    ]

    gathered = 0

    for topic in topics:
        lines.append("━━━━━━━━━━━━━━━━")
        lines.append("📌 " + topic.title())

        try:
            result = tavily_search(
                topic + " latest updates",
                3,
                "news",
                "day",
            )

            if result.get("status") != "ok":
                lines.append("ਖ਼ਬਰਾਂ ਉਪਲਬਧ ਨਹੀਂ: source unavailable")
                continue

            gathered += 1
            answer = result.get("answer")
            if answer:
                lines.append(str(answer).strip())

            for item in result.get("results", [])[:3]:
                if not isinstance(item, dict):
                    continue
                title = item.get("title")
                url = item.get("url")
                if title:
                    lines.append("• " + str(title).strip())
                if url:
                    lines.append(str(url).strip())

        except ProviderError as exc:
            lines.append("Search error: " + str(exc)[:200])

        lines.append("")

    if gathered == 0:
        lines.append("⚠️ ਕੋਈ ਵੀ topic ਸਫਲਤਾਪੂਰਵਕ retrieve ਨਹੀਂ ਹੋਇਆ।")

    lines.extend([
        "━━━━━━━━━━━━━━━━",
        "Source: Tavily News",
        "AETHER AI Automatic Briefing",
    ])

    return "\n".join(lines)


def run_daily_briefing() -> int:
    topics = get_topics()

    if not topics:
        print("No briefing topics configured.")
        return 1

    message = build_briefing(topics)
    chunks = split_message(message)

    for index, chunk in enumerate(chunks, start=1):
        result = send_telegram_message(chunk)

        if result.get("status") != "ok":
            print(
                "Telegram delivery failed on message "
                + str(index) + "/" + str(len(chunks))
                + ": " + str(result.get("reason", "unknown error"))
            )
            return 1

    print(
        "Daily briefing delivered successfully. "
        + str(len(chunks)) + " Telegram message(s)."
    )
    return 0


if __name__ == "__main__":
    sys.exit(run_daily_briefing())
