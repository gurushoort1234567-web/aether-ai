"""Social-media MCP tools for AETHER AI.

Only Instagram and YouTube are supported. Draft-generation tools use the configured
AI provider. Live reads/research and publishing fail closed until official adapters exist.
"""
import json
import os
from mcp.server.fastmcp import Context

SUPPORTED_PLATFORMS = ("instagram", "youtube")


def _json(data):
    return json.dumps(data, ensure_ascii=False)


def _validate_platform(platform, allow_all=False):
    value = (platform or "").strip().lower()
    allowed = SUPPORTED_PLATFORMS + (("all",) if allow_all else ())
    if value not in allowed:
        return None
    return value


def _draft(ai_generate, instruction):
    return ai_generate(instruction, "auto")


def register_social_tools(mcp, ai_generate, get_approved_task=None, search_fn=None, authenticate_request=None):
    """Register all 13 Social Media Manager tools."""

    @mcp.tool()
    def social_account_status(platform: str = "all") -> str:
        """Show Instagram/YouTube credential presence; this does not verify API connectivity."""
        selected = _validate_platform(platform, allow_all=True)
        if selected is None:
            return _json({"error": "Unsupported platform", "supported": ["instagram", "youtube", "all"]})
        names = SUPPORTED_PLATFORMS if selected == "all" else (selected,)
        accounts = {}
        for name in names:
            accounts[name] = {
                "credentials_present": bool(os.environ.get(name.upper() + "_ACCESS_TOKEN")),
                "connection_verified": False,
                "note": "Official API adapter and permission check are not configured."
            }
        return _json({"accounts": accounts})

    @mcp.tool()
    def social_get_profile(platform: str, account_id: str = "") -> str:
        """Read an Instagram or YouTube profile through an official API when configured."""
        selected = _validate_platform(platform)
        if not selected:
            return _json({"error": "platform must be instagram or youtube"})
        return _json({"status": "unavailable", "platform": selected, "account_id": account_id,
                      "reason": "Official platform API adapter is not configured."})

    @mcp.tool()
    def social_get_analytics(platform: str, account_id: str = "",
                             metrics: str = "views,likes,followers") -> str:
        """Read platform analytics with source timestamps when an official adapter exists."""
        selected = _validate_platform(platform)
        if not selected:
            return _json({"error": "platform must be instagram or youtube"})
        return _json({"status": "unavailable", "platform": selected,
                      "requested_metrics": [m.strip() for m in metrics.split(",") if m.strip()],
                      "reason": "Official analytics API adapter is not configured; no metrics were fabricated."})

    @mcp.tool()
    def social_get_comments(platform: str, account_id: str = "",
                            post_id: str = "", limit: int = 20) -> str:
        """Read comments from an Instagram or YouTube account; read-only."""
        selected = _validate_platform(platform)
        if not selected:
            return _json({"error": "platform must be instagram or youtube"})
        return _json({"status": "unavailable", "platform": selected,
                      "limit": max(1, min(int(limit), 100)),
                      "reason": "Official comments API adapter is not configured."})

    @mcp.tool()
    def social_reply_suggest(comment: str, post_context: str = "",
                             tone: str = "friendly", language: str = "Punjabi") -> str:
        """Suggest a comment reply. Draft only; never sends it."""
        if not comment.strip():
            return _json({"error": "Please provide a comment."})
        return _draft(ai_generate,
            "Write one helpful social-media reply draft. Do not claim it was sent. "
            f"Language: {language}. Tone: {tone}. Context: {post_context}. Comment: {comment}")

    @mcp.tool()
    def social_create_post(topic: str, platform: str = "instagram",
                           audience: str = "general", tone: str = "engaging",
                           call_to_action: str = "") -> str:
        """Create an Instagram or YouTube Community post draft; never publishes."""
        selected = _validate_platform(platform)
        if not selected:
            return _json({"error": "platform must be instagram or youtube"})
        if not topic.strip():
            return _json({"error": "Please provide a post topic."})
        return _draft(ai_generate,
            "Create a ready-to-review post draft. Never publish it. "
            f"Platform: {selected}; audience: {audience}; tone: {tone}; "
            f"call to action: {call_to_action}; topic: {topic}. Return draft text.")

    @mcp.tool()
    def social_create_caption(topic: str, platform: str = "instagram",
                              keywords: str = "", language: str = "Punjabi") -> str:
        """Create a caption and hashtag suggestions for Instagram or YouTube."""
        selected = _validate_platform(platform)
        if not selected:
            return _json({"error": "platform must be instagram or youtube"})
        if not topic.strip():
            return _json({"error": "Please provide a topic."})
        return _draft(ai_generate,
            f"Write a {language} caption for {selected}. Topic: {topic}. Keywords: {keywords}. "
            "Include relevant hashtags only and label the result as a draft.")

    @mcp.tool()
    def social_content_calendar(topic: str, frequency: str = "3 posts per week",
                                duration_days: int = 7, platform: str = "instagram") -> str:
        """Generate a proposed content calendar; does not schedule or publish posts."""
        selected = _validate_platform(platform)
        if not selected:
            return _json({"error": "platform must be instagram or youtube"})
        if not 1 <= int(duration_days) <= 90:
            return _json({"error": "duration_days must be between 1 and 90."})
        return _draft(ai_generate,
            "Create a proposed content calendar, not a live scheduled job. "
            f"Topic: {topic}; platform: {selected}; frequency: {frequency}; "
            f"duration: {duration_days} days. Include formats and ideas.")

    @mcp.tool()
    def social_trend_research(topic: str, platform: str = "all",
                              region: str = "global") -> str:
        """Research current Instagram/YouTube trends only when a live source is configured."""
        selected = _validate_platform(platform, allow_all=True)
        if not selected:
            return _json({"error": "platform must be instagram, youtube, or all"})
        if search_fn is None:
            return _json({"status": "unavailable", "topic": topic, "platform": selected,
                          "region": region, "reason": "No live trend-research source is configured."})
        try:
            result = search_fn(f"Recent {selected} content trends about {topic} in {region}", 5, "news", "week")
            result.update({"topic": topic, "platform": selected, "region": region,
                           "note": "Web research signals only; not official platform trend analytics."})
            return _json(result)
        except Exception as exc:
            return _json({"status": "provider_error", "reason": type(exc).__name__})

    @mcp.tool()
    def social_publish_post(platform: str, account_id: str, post_text: str,
                            approval_id: str, ctx: Context, scheduled_time: str = "") -> str:
        """Publish only after exact approval; currently blocked until an official adapter exists."""
        selected = _validate_platform(platform)
        if not selected:
            return _json({"error": "platform must be instagram or youtube"})
        if not all(v.strip() for v in (account_id, post_text, approval_id)):
            return _json({"error": "account_id, post_text and approval_id are required."})
        profile = authenticate_request(ctx) if authenticate_request else None
        if profile is None:
            return _json({"error": "Valid profile token required."})
        if get_approved_task is None:
            return _json({"status": "blocked", "reason": "Approval verifier is not configured."})
        task = get_approved_task(approval_id, user_id=profile["user_id"])
        if not task or task.get("status") != "approved_for_next_step":
            return _json({"status": "blocked", "reason": "A valid approved task is required."})
        return _json({"status": "blocked", "approval_verified": True,
                      "reason": "Official publishing adapter is not configured. Nothing was published."})

    @mcp.tool()
    def social_post_ideas(topic: str, audience: str = "general",
                          count: int = 10, platform: str = "instagram") -> str:
        """Generate Instagram or YouTube post ideas; suggestions only."""
        selected = _validate_platform(platform)
        if not selected:
            return _json({"error": "platform must be instagram or youtube"})
        if not topic.strip():
            return _json({"error": "Please provide a topic."})
        count = max(1, min(int(count), 25))
        return _draft(ai_generate,
            f"Generate {count} distinct {selected} post ideas for {topic}, audience {audience}. "
            "Make them actionable and label as suggestions.")

    @mcp.tool()
    def social_create_content(topic: str, content_type: str = "short video script",
                              audience: str = "general", language: str = "Punjabi",
                              duration_seconds: int = 60, platform: str = "instagram") -> str:
        """Generate Instagram Reels or YouTube video/Shorts drafts."""
        selected = _validate_platform(platform)
        if not selected:
            return _json({"error": "platform must be instagram or youtube"})
        if not topic.strip():
            return _json({"error": "Please provide a topic."})
        duration_seconds = max(15, min(int(duration_seconds), 600))
        return _draft(ai_generate,
            f"Create a {content_type} for {selected} in {language}, for {audience}. "
            f"Topic: {topic}. Target duration: {duration_seconds} seconds. "
            "Include a hook, main content and closing call-to-action. Draft only.")

    @mcp.tool()
    def social_content_research(topic: str, competitors: str = "",
                                platform: str = "all", region: str = "global") -> str:
        """Research Instagram/YouTube topics and competitors when live sources are configured."""
        selected = _validate_platform(platform, allow_all=True)
        if not selected:
            return _json({"error": "platform must be instagram, youtube, or all"})
        if search_fn is None:
            return _json({"status": "unavailable", "topic": topic, "competitors": competitors,
                          "platform": selected, "region": region,
                          "reason": "No live web/social research connector is configured."})
        try:
            query = f"{selected} content research about {topic} in {region}"
            if competitors.strip():
                query += f"; competitor research: {competitors}"
            result = search_fn(query, 5, "general")
            result.update({"topic": topic, "competitors": competitors, "platform": selected,
                           "region": region,
                           "note": "Public web research only; private account analytics are not accessed."})
            return _json(result)
        except Exception as exc:
            return _json({"status": "provider_error", "reason": type(exc).__name__})
