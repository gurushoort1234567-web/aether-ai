"""Core intelligence tools with authenticated, persistent personal storage."""

import json
import os
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

from mcp.server.fastmcp import Context
from api_clients import ProviderError, tavily_search

from agent_core import (
    DEFAULT_DB,
    set_preference as core_set_preference,
    get_preferences as core_get_preferences,
    create_reminder as core_create_reminder,
    get_reminders as core_get_reminders,
    update_reminder as core_update_reminder,
    cancel_reminder as core_cancel_reminder,
)


def _j(data):
    return json.dumps(data, ensure_ascii=False)


def register_intelligence_tools(
    mcp, ai_generate, authenticate_request=None, db_path=None
):
    """Register intelligence tools with fail-closed personal data access."""

    def _profile(ctx):
        if authenticate_request is None or ctx is None:
            return None
        try:
            return authenticate_request(ctx)
        except Exception:
            return None

    def _user_id(ctx):
        profile = _profile(ctx)
        if not isinstance(profile, dict) or not profile.get("user_id"):
            return None
        return profile["user_id"]

    def _personal_error():
        return _j({"error": "Valid profile token required."})

    @mcp.tool()
    def web_search(query: str, limit: int = 5) -> str:
        """Search the live web through Tavily."""
        if not isinstance(query, str) or not query.strip():
            return _j({"error": "query is required"})
        try:
            limit = max(1, min(int(limit), 10))
            return _j(tavily_search(query, limit, "general"))
        except (ValueError, TypeError, OverflowError) as exc:
            return _j({"error": str(exc)})
        except ProviderError as exc:
            return _j({"status": "provider_error", "reason": str(exc)})

    @mcp.tool()
    def summarize_information(
        text: str, style: str = "concise", language: str = "Punjabi"
    ) -> str:
        """Summarize user-provided information."""
        if not isinstance(text, str) or not text.strip():
            return _j({"error": "text is required"})
        return ai_generate(
            f"Summarize the following information in {language}, style {style}. "
            f"Do not add unsupported facts.\n\n{text}",
            "auto",
        )

    @mcp.tool()
    def compare_information(
        item_a: str,
        item_b: str,
        criteria: str = "features, benefits, risks",
    ) -> str:
        """Compare two user-provided items."""
        if not all(isinstance(x, str) and x.strip() for x in (item_a, item_b)):
            return _j({"error": "item_a and item_b are required"})
        return ai_generate(
            f"Compare these items using criteria: {criteria}. "
            "Identify unknowns and do not invent specifications.\nA: "
            + item_a + "\nB: " + item_b,
            "auto",
        )

    @mcp.tool()
    def daily_briefing(
        topics: str = "finance,gaming,technology,important news",
        language: str = "Punjabi",
    ) -> str:
        """Build an on-demand briefing; does not schedule delivery."""
        if not isinstance(topics, str):
            return _j({"error": "topics must be text"})
        topic_list = [x.strip() for x in topics.split(",") if x.strip()][:5]
        gathered, errors = [], []
        for topic in topic_list:
            try:
                result = tavily_search(topic + " latest updates", 3, "news", "day")
                if result.get("status") == "ok":
                    gathered.append({
                        "topic": topic,
                        "answer": result.get("answer"),
                        "results": result.get("results", []),
                    })
                else:
                    errors.append(result.get("reason", "source unavailable"))
            except ProviderError as exc:
                errors.append(str(exc))
        return _j({
            "status": "ok" if gathered else "unavailable",
            "created_at": datetime.now(timezone.utc).isoformat(),
            "topics": topic_list,
            "sources": gathered,
            "source_errors": errors,
            "language": language,
            "scheduled": False,
            "delivery_configured": False,
            "note": "On-demand briefing only. No automatic delivery is configured.",
        })

    @mcp.tool()
    def set_user_preferences(key: str, value: str, ctx: Context) -> str:
        """Save a persistent preference for the authenticated profile."""
        user_id = _user_id(ctx)
        if not user_id:
            return _personal_error()
        try:
            result = core_set_preference(key, value, db_path, user_id=user_id)
            return _j({"status": "saved", **result})
        except ValueError as exc:
            return _j({"error": str(exc)})

    @mcp.tool()
    def get_user_preferences(ctx: Context, key: str = "") -> str:
        """Read preferences belonging only to the authenticated profile."""
        user_id = _user_id(ctx)
        if not user_id:
            return _personal_error()
        try:
            return _j({
                "preferences": core_get_preferences(key, db_path, user_id=user_id),
                "storage": "persistent_sqlite",
            })
        except ValueError as exc:
            return _j({"error": str(exc)})

    @mcp.tool()
    def create_reminder(
        title: str, due_at: str, ctx: Context, note: str = ""
    ) -> str:
        """Record a persistent reminder; no notification is scheduled."""
        user_id = _user_id(ctx)
        if not user_id:
            return _personal_error()
        try:
            result = core_create_reminder(
                title, due_at, note, db_path, user_id=user_id
            )
            return _j({
                "reminder": result,
                "warning": "Recorded only. No notification has been scheduled.",
            })
        except ValueError as exc:
            return _j({"error": str(exc)})

    @mcp.tool()
    def get_reminders(ctx: Context, limit: int = 25) -> str:
        """List reminders belonging only to the authenticated profile."""
        user_id = _user_id(ctx)
        if not user_id:
            return _personal_error()
        try:
            return _j({
                "reminders": core_get_reminders(
                    limit, db_path, user_id=user_id
                ),
                "scheduled_notifications": False,
            })
        except ValueError as exc:
            return _j({"error": str(exc)})

    @mcp.tool()
    def update_reminder(
        reminder_id: str,
        ctx: Context,
        title: str = None,
        due_at: str = None,
        note: str = None,
    ) -> str:
        """Update a reminder owned by the authenticated profile."""
        user_id = _user_id(ctx)
        if not user_id:
            return _personal_error()
        try:
            result = core_update_reminder(
                reminder_id, title, due_at, note, db_path, user_id=user_id
            )
            return _j(result)
        except ValueError as exc:
            return _j({"error": str(exc)})

    @mcp.tool()
    def cancel_reminder(reminder_id: str, ctx: Context) -> str:
        """Cancel a reminder record owned by the authenticated profile."""
        user_id = _user_id(ctx)
        if not user_id:
            return _personal_error()
        try:
            return _j(core_cancel_reminder(
                reminder_id, db_path, user_id=user_id
            ))
        except ValueError as exc:
            return _j({"error": str(exc)})

    @mcp.tool()
    def agent_self_check() -> str:
        """Report configured capability presence without exposing secrets."""
        return _j({
            "status": "basic_check_only",
            "ai_provider_keys_present": {
                "gemini": bool(os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY")),
                "groq": bool(os.environ.get("GROQ_API_KEY")),
            },
            "data_provider_keys_present": {
                "indianapi": bool(os.environ.get("INDIANAPI_KEY")),
                "coingecko": bool(os.environ.get("COINGECKO_API_KEY")),
                "tavily": bool(os.environ.get("TAVILY_API_KEY")),
            },
            "live_web": bool(os.environ.get("TAVILY_API_KEY")),
            "live_market_data": bool(os.environ.get("INDIANAPI_KEY") or os.environ.get("COINGECKO_API_KEY")),
            "social_api_adapters": False,
            "scheduler": False,
            "note": "Key presence only; no external connectivity checks were performed.",
        })

    @mcp.tool()
    def agent_suggest_improvement(area: str = "overall") -> str:
        """Suggest safe improvements without modifying code or settings."""
        if not isinstance(area, str):
            return _j({"error": "area must be text"})
        return ai_generate(
            f"Suggest safe, practical improvements for AETHER AI in this area: {area}. "
            "Do not claim to make changes. Prioritize privacy, reliability and user approval.",
            "auto",
        )

    @mcp.tool()
    def get_datetime_context() -> str:
        """Return current UTC and India local time with timezone information."""
        utc_now = datetime.now(timezone.utc)
        india_now = utc_now.astimezone(ZoneInfo("Asia/Kolkata"))
        return _j({
            "utc": utc_now.isoformat(),
            "india": india_now.isoformat(),
            "timezone": "Asia/Kolkata",
            "note": "Current system time; not a scheduling or notification service.",
        })

    @mcp.tool()
    def get_agent_capabilities() -> str:
        """Describe implemented capabilities and known limitations."""
        return _j({
            "intelligence": ["web_search", "summarize_information",
                             "compare_information", "daily_briefing"],
            "personal_storage": ["preferences", "reminders"],
            "personal_storage_requires_profile_authentication": True,
            "reminder_notifications": False,
            "automatic_trading": False,
            "automatic_social_publishing": False,
            "payments": False,
            "external_actions_require_separate_approval": True,
        })

    @mcp.tool()
    def get_storage_status() -> str:
        """Report storage configuration without exposing local filesystem paths."""
        configured_db = db_path or DEFAULT_DB
        is_memory = configured_db == ":memory:"
        exists = False if is_memory else os.path.isfile(configured_db)
        return _j({
            "backend": "SQLite",
            "persistent": not is_memory,
            "database_initialized": exists,
            "database_configured": bool(configured_db),
            "personal_data_is_profile_scoped": True,
            "database_path_disclosed": False,
        })
