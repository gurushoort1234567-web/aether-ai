"""Gaming information and AI-guidance tools."""
import json


def _j(x):
    return json.dumps(x, ensure_ascii=False)


def register_gaming_tools(mcp, ai_generate):
    def unavailable(kind, game, detail=""):
        return _j({"status": "unavailable", "category": kind, "game": game,
                   "detail": detail, "reason": "No verified live gaming-news/data source is configured."})

    @mcp.tool()
    def get_gaming_news(game: str = "gaming", region: str = "global") -> str:
        """Get current gaming news when a reliable news source is configured."""
        return unavailable("news", game, region)

    @mcp.tool()
    def get_game_updates(game: str) -> str:
        """Get current game patch/update information from a verified source."""
        return unavailable("updates", game)

    @mcp.tool()
    def get_game_events(game: str, region: str = "global") -> str:
        """Get current game events and schedules from a verified source."""
        return unavailable("events", game, region)

    @mcp.tool()
    def get_game_guides(game: str, topic: str, skill_level: str = "beginner") -> str:
        """Generate a general game guide; live patch-specific details must be verified."""
        if not game.strip() or not topic.strip():
            return _j({"error": "game and topic are required"})
        return ai_generate(
            f"Create a {skill_level}-level guide for {game} about {topic}. "
            "Label general advice clearly and warn that patch-specific details may change.", "auto")

    @mcp.tool()
    def get_game_strategies(game: str, mode: str = "ranked",
                            play_style: str = "balanced") -> str:
        """Generate game strategies tailored to mode and play style."""
        if not game.strip():
            return _j({"error": "game is required"})
        return ai_generate(f"Suggest practical strategies for {game}, mode {mode}, play style {play_style}. "
                           "Separate general tactics from patch-dependent claims.", "auto")

    @mcp.tool()
    def get_game_recommendations(platform: str = "Android",
                                 genres: str = "action,adventure",
                                 budget: str = "free") -> str:
        """Suggest games based on platform, genres and budget; availability must be checked."""
        return ai_generate(f"Recommend games for platform {platform}, genres {genres}, budget {budget}. "
                           "Do not claim current store availability or pricing without verification.", "auto")

    @mcp.tool()
    def get_game_requirements(game: str, platform: str = "Android") -> str:
        """Explain how to verify a game's device requirements; no live spec database is connected."""
        return unavailable("requirements", game, platform)

    @mcp.tool()
    def get_gaming_tournaments(game: str = "all", region: str = "global") -> str:
        """Get current gaming tournament information from a verified source."""
        return unavailable("tournaments", game, region)

    @mcp.tool()
    def get_gaming_esports_news(game: str = "esports", region: str = "global") -> str:
        """Get current esports news from a verified source."""
        return unavailable("esports_news", game, region)

    @mcp.tool()
    def get_gaming_tips(game: str, situation: str = "general",
                        skill_level: str = "beginner") -> str:
        """Generate practical gaming tips for a specified situation."""
        if not game.strip():
            return _j({"error": "game is required"})
        return ai_generate(f"Give {skill_level} tips for {game}, situation: {situation}. "
                           "Avoid inventing current patch facts.", "auto")
