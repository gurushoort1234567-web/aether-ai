"""Core intelligence tools with explicit integration boundaries."""
import json
import os
from datetime import datetime, timezone
from api_clients import ProviderError, tavily_search

_PREFERENCES = {}
_REMINDERS = []


def _j(x):
    return json.dumps(x, ensure_ascii=False)


def register_intelligence_tools(mcp, ai_generate):
    @mcp.tool()
    def web_search(query: str, limit: int = 5) -> str:
        """Search the live web through Tavily, returning titles, snippets and source URLs."""
        if not query.strip():
            return _j({"error": "query is required"})
        try:
            return _j(tavily_search(query, max(1, min(int(limit), 10)), "general"))
        except ProviderError as exc:
            return _j({"status": "provider_error", "reason": str(exc)})

    @mcp.tool()
    def summarize_information(text: str, style: str = "concise",
                              language: str = "Punjabi") -> str:
        """Summarize user-provided information in the requested language."""
        if not text.strip():
            return _j({"error": "text is required"})
        return ai_generate(f"Summarize the following information in {language}, style {style}. "
                           f"Do not add unsupported facts.\n\n{text}", "auto")

    @mcp.tool()
    def compare_information(item_a: str, item_b: str,
                            criteria: str = "features, benefits, risks") -> str:
        """Compare two user-provided items using explicit criteria."""
        if not item_a.strip() or not item_b.strip():
            return _j({"error": "item_a and item_b are required"})
        return ai_generate(f"Compare these items using criteria: {criteria}. "
                           "Identify unknowns and do not invent specifications.\nA: "
                           + item_a + "\nB: " + item_b, "auto")

    @mcp.tool()
    def daily_briefing(topics: str = "finance,gaming,technology,important news",
                       language: str = "Punjabi") -> str:
        """Build an on-demand briefing from Tavily search; this does not schedule delivery."""
        topic_list = [x.strip() for x in topics.split(",") if x.strip()]
        gathered = []
        errors = []
        for topic in topic_list[:5]:
            try:
                result = tavily_search(topic + " latest updates", 3, "news", "day")
                if result.get("status") == "ok":
                    gathered.append({"topic": topic, "answer": result.get("answer"),
                                     "results": result.get("results", [])})
                else:
                    errors.append(result.get("reason", "source unavailable"))
            except ProviderError as exc:
                errors.append(str(exc))
        return _j({"status": "ok" if gathered else "unavailable",
                   "created_at": datetime.now(timezone.utc).isoformat(),
                   "topics": topic_list, "sources": gathered, "source_errors": errors,
                   "language": language, "scheduled": False, "delivery_configured": False,
                   "note": "On-demand briefing only. No automatic schedule or notification delivery is configured."})

    @mcp.tool()
    def set_user_preferences(key: str, value: str) -> str:
        """Set a non-secret runtime preference; current storage lasts only until server restart."""
        if not key.strip() or not value.strip():
            return _j({"error": "key and value are required"})
        if any(word in key.lower() for word in ("password", "token", "secret", "api_key", "credential")):
            return _j({"error": "Secrets and credentials must not be stored as preferences."})
        _PREFERENCES[key.strip()] = value.strip()
        return _j({"status": "saved_in_runtime_only", "key": key.strip(),
                   "note": "This preference is not persistent and resets when the server restarts."})

    @mcp.tool()
    def get_user_preferences(key: str = "") -> str:
        """Read runtime preferences; does not expose credentials."""
        if key:
            return _j({"key": key, "value": _PREFERENCES.get(key)})
        return _j({"preferences": dict(_PREFERENCES),
                   "storage": "runtime_only_until_restart"})

    @mcp.tool()
    def create_reminder(title: str, due_at: str, note: str = "") -> str:
        """Record a reminder request in memory; does not schedule notifications."""
        if not title.strip() or not due_at.strip():
            return _j({"error": "title and due_at are required"})
        item = {"id": str(len(_REMINDERS) + 1), "title": title.strip(),
                "due_at": due_at.strip(), "note": note, "status": "recorded_not_scheduled"}
        _REMINDERS.append(item)
        return _j({"reminder": item,
                   "warning": "No scheduler or notification channel is configured; this will not alert you."})

    @mcp.tool()
    def get_reminders() -> str:
        """List reminders recorded in this server runtime; not scheduled notifications."""
        return _j({"reminders": list(_REMINDERS), "scheduled_notifications": False})

    @mcp.tool()
    def agent_self_check() -> str:
        """Report configured capability presence without exposing secrets."""
        return _j({"status": "basic_check_only", "ai_provider_keys_present": {
            "gemini": bool(os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY")),
            "groq": bool(os.environ.get("GROQ_API_KEY"))},
            "data_provider_keys_present": {
                "indianapi": bool(os.environ.get("INDIANAPI_KEY")),
                "coingecko": bool(os.environ.get("COINGECKO_API_KEY")),
                "tavily": bool(os.environ.get("TAVILY_API_KEY"))},
            "live_web": bool(os.environ.get("TAVILY_API_KEY")),
            "live_market_data": bool(os.environ.get("INDIANAPI_KEY") or os.environ.get("COINGECKO_API_KEY")),
            "social_api_adapters": False, "scheduler": False,
            "note": "Key presence only; no external connectivity checks were performed."})

    @mcp.tool()
    def agent_suggest_improvement(area: str = "overall") -> str:
        """Suggest safe product improvements; does not modify code or settings."""
        return ai_generate(f"Suggest safe, practical improvements for AETHER AI in this area: {area}. "
                           "Do not claim to make changes. Prioritize privacy, reliability and user approval.", "auto")
