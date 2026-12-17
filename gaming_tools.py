"""Gaming information and AI-guidance tools."""
import json
from api_clients import ProviderError, tavily_search


def _j(x):
    return json.dumps(x, ensure_ascii=False)


def register_gaming_tools(mcp, ai_generate):
    def unavailable(kind, game, detail=""):
        try:
            result = tavily_search(f"{game} {kind} {detail} latest news updates", 5, "news", "week")
            if result.get("status") == "ok":
                result.update({"category": kind, "game": game})
                return _j(result)
            return _j({"status": "unavailable", "category": kind, "game": game,
                       "detail": detail, "reason": result.get("reason", "No live gaming source configured.")})
        except ProviderError as exc:
            return _j({"status": "provider_error", "category": kind, "game": game,
                       "reason": str(exc)})

    @mcp.tool()
    def get_gaming_news(game: str = "gaming", region: str = "global") -> str:
        """Get recent gaming news via Tavily; results include source URLs."""
        return unavailable("gaming news", game, region)

    @mcp.tool()
    def get_game_updates(game: str) -> str:
        """Search recent game patch and update information via Tavily."""
        return unavailable("game updates", game)

    @mcp.tool()
    def get_game_events(game: str, region: str = "global") -> str:
        """Search current game events and schedules via Tavily."""
        return unavailable("game events", game + " " + region)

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
        """Search for published game device requirements via Tavily."""
        return unavailable("device requirements", game, platform)

    @mcp.tool()
    def get_gaming_tournaments(game: str = "all", region: str = "global") -> str:
        """Search current gaming tournament information via Tavily."""
        return unavailable("gaming tournaments", game, region)

    @mcp.tool()
    def get_gaming_esports_news(game: str = "esports", region: str = "global") -> str:
        """Search recent esports news via Tavily."""
        return unavailable("esports news", game, region)

    @mcp.tool()
    def get_gaming_tips(game: str, situation: str = "general",
                        skill_level: str = "beginner") -> str:
        """Generate practical gaming tips for a specified situation."""
        if not game.strip():
            return _j({"error": "game is required"})
        return ai_generate(f"Give {skill_level} tips for {game}, situation: {situation}. "
                           "Avoid inventing current patch facts.", "auto")
