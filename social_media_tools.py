"""Social-media MCP tools for AETHER AI.

Draft-generation tools use the configured AI provider. Platform reads, live research,
and publishing fail closed until official API adapters are configured.
"""
import json
import os


def _json(data):
    return json.dumps(data, ensure_ascii=False)


def _draft(ai_generate, instruction):
    result = ai_generate(instruction, "auto")
    return result


def register_social_tools(mcp, ai_generate, get_approved_task=None):
    """Register all 13 Social Media Manager tools on the supplied FastMCP instance."""

    @mcp.tool()
    def social_account_status(platform: str = "all") -> str:
        """Show configured social-platform credentials without exposing secrets; credentials do not prove API connectivity."""
        platforms = ("instagram", "facebook", "youtube", "tiktok")
        selected = platforms if platform.strip().lower() == "all" else (platform.strip().lower(),)
        result = {}
        for name in selected:
            if name not in platforms:
                return _json({"error": "Unsupported platform", "supported": list(platforms)})
            result[name] = {
                "credentials_present": bool(os.environ.get(name.upper() + "_ACCESS_TOKEN")),
                "connection_verified": False,
                "note": "Official API adapter and permission check are not yet configured."
            }
        return _json({"accounts": result})

    @mcp.tool()
    def social_get_profile(platform: str, account_id: str = "") -> str:
        """Read a social profile through an official platform API; reports clearly when no adapter is configured."""
        return _json({"status": "unavailable", "platform": platform,
                      "reason": "Official platform API adapter is not configured.",
                      "account_id": account_id})

    @mcp.tool()
    def social_get_analytics(platform: str, account_id: str = "",
                             metrics: str = "views,likes,followers") -> str:
        """Read views, likes and follower analytics with source timestamps when a platform adapter is configured."""
        return _json({"status": "unavailable", "platform": platform,
                      "requested_metrics": metrics.split(","),
                      "reason": "Official analytics API adapter is not configured; no metrics were fabricated."})

    @mcp.tool()
    def social_get_comments(platform: str, account_id: str = "",
                            post_id: str = "", limit: int = 20) -> str:
        """Read recent comments from a connected social account; read-only."""
        return _json({"status": "unavailable", "platform": platform,
                      "reason": "Official comments API adapter is not configured."})

    @mcp.tool()
    def social_reply_suggest(comment: str, post_context: str = "",
                             tone: str = "friendly", language: str = "Punjabi") -> str:
        """Suggest a reply to a comment. Creates a draft only and never sends it."""
        if not comment.strip():
            return _json({"error": "Please provide a comment."})
        prompt = (
            "Write one helpful social-media reply draft. Do not claim it was sent. "
            f"Language: {language}. Tone: {tone}. Post context: {post_context}. "
            f"Comment: {comment}"
        )
        return _draft(ai_generate, prompt)

    @mcp.tool()
    def social_create_post(topic: str, platform: str = "general",
                           audience: str = "general", tone: str = "engaging",
                           call_to_action: str = "") -> str:
        """Create a social-media post draft; does not publish."""
        if not topic.strip():
            return _json({"error": "Please provide a post topic."})
        return _draft(ai_generate,
            "Create a ready-to-review social-media post draft. Never publish it. "
            f"Platform: {platform}; audience: {audience}; tone: {tone}; "
            f"call to action: {call_to_action}; topic: {topic}. "
            "Return post text and a short note for the user.")

    @mcp.tool()
    def social_create_caption(topic: str, platform: str = "instagram",
                              keywords: str = "", language: str = "Punjabi") -> str:
        """Create a caption and relevant hashtag suggestions; draft only."""
        if not topic.strip():
            return _json({"error": "Please provide a topic."})
        return _draft(ai_generate,
            f"Write a {language} caption for {platform}. Topic: {topic}. "
            f"Keywords: {keywords}. Include relevant hashtags, avoid unrelated tags, "
            "and label the result as a draft.")

    @mcp.tool()
    def social_content_calendar(topic: str, frequency: str = "3 posts per week",
                                duration_days: int = 7,
                                platform: str = "general") -> str:
        """Generate a proposed posting schedule; this does not schedule or publish posts."""
        if duration_days < 1 or duration_days > 90:
            return _json({"error": "duration_days must be between 1 and 90."})
        return _draft(ai_generate,
            "Create a proposed social-media content calendar, not a live scheduled job. "
            f"Topic: {topic}; platform: {platform}; frequency: {frequency}; "
            f"duration: {duration_days} days. Return dates/day labels, formats and ideas.")

    @mcp.tool()
    def social_trend_research(topic: str, platform: str = "all",
                              region: str = "global") -> str:
        """Research live social trends only when a current research connector is configured."""
        return _json({"status": "unavailable", "topic": topic, "platform": platform,
                      "region": region,
                      "reason": "No live trend-research source is configured. This tool will not invent current trends."})

    @mcp.tool()
    def social_publish_post(platform: str, account_id: str, post_text: str,
                            approval_id: str, scheduled_time: str = "") -> str:
        """Publish only after matching approval; currently fails closed until an official publishing adapter is configured."""
        if not all(value.strip() for value in (platform, account_id, post_text, approval_id)):
            return _json({"error": "platform, account_id, post_text and approval_id are required."})
        if get_approved_task is None:
            return _json({"status": "blocked", "reason": "Approval verifier is not configured."})
        task = get_approved_task(approval_id)
        if not task or task.get("status") != "approved_for_next_step":
            return _json({"status": "blocked", "reason": "A valid approved task is required."})
        return _json({"status": "blocked", "approval_verified": True,
                      "reason": "Official platform publishing adapter is not configured. Nothing was published."})

    @mcp.tool()
    def social_post_ideas(topic: str, audience: str = "general",
                          count: int = 10, platform: str = "general") -> str:
        """Generate social-media post ideas; draft suggestions only."""
        if not topic.strip():
            return _json({"error": "Please provide a topic."})
        count = max(1, min(int(count), 25))
        return _draft(ai_generate,
            f"Generate {count} distinct post ideas for topic {topic}, audience {audience}, "
            f"platform {platform}. Make them actionable and label as suggestions.")

    @mcp.tool()
    def social_create_content(topic: str, content_type: str = "short video script",
                              audience: str = "general", language: str = "Punjabi",
                              duration_seconds: int = 60) -> str:
        """Generate social content drafts such as reels scripts, shorts and carousels."""
        if not topic.strip():
            return _json({"error": "Please provide a topic."})
        duration_seconds = max(15, min(int(duration_seconds), 600))
        return _draft(ai_generate,
            f"Create a {content_type} in {language} for {audience}. Topic: {topic}. "
            f"Target duration: {duration_seconds} seconds. Include a hook, main content "
            "and closing call-to-action. This is a draft, not a published item.")

    @mcp.tool()
    def social_content_research(topic: str, competitors: str = "",
                                platform: str = "all", region: str = "global") -> str:
        """Research a topic and competitors using live sources when configured."""
        return _json({"status": "unavailable", "topic": topic, "competitors": competitors,
                      "platform": platform, "region": region,
                      "reason": "No live web/social research connector is configured. No research findings were fabricated."})
