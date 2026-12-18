"""Gaming information and AI-guidance tools."""
import json
from api_clients import ProviderError, tavily_search


def _j(x):
    return json.dumps(x, ensure_ascii=False)


def register_gaming_tools(mcp, ai_generate):
    def _search_terms(kind, game, detail):
        # BGMI is also an acronym used by unrelated organizations. Expand it
        # to the actual game title so search results stay in the right domain.
        game_name = game.strip()
        if game_name.lower() in {"bgmi", "battlegrounds mobile india"}:
            game_name = '"Battlegrounds Mobile India" BGMI'
        context = detail.strip()
        searches = {
            "gaming news": f'{game_name} gaming news {context} official esports game industry',
            "game updates": f'{game_name} official patch notes game update version release',
            "game events": f'{game_name} official in-game events schedule event rewards',
            "device requirements": f'{game_name} Android minimum recommended device requirements RAM OS processor official',
            "gaming tournaments": f'{game_name} esports tournament {context} schedule registration results',
            "esports news": f'{game_name} esports news {context} team roster players tournament',
        }
        return searches.get(kind, f'{game_name} {kind} {context} official latest')

    def unavailable(kind, game, detail=""):
        try:
            query = _search_terms(kind, game, detail)
            # Device specifications are evergreen facts; other categories are
            # time-sensitive and should prioritize recent reporting.
            time_range = None if kind == "device requirements" else "week"
            topic = "general" if kind == "device requirements" else "news"
            result = tavily_search(query, 5, topic, time_range)
            if result.get("status") == "ok":
                results = result.get("results") or []
                result.update({"category": kind, "game": game})
                if not results:
                    result["status"] = "no_relevant_results"
                    result["reason"] = "The search provider returned no source results; no facts are inferred."
                return _j(result)
            return _j({"status": "unavailable", "category": kind, "game": game,
                       "detail": detail, "reason": result.get("reason", "No live gaming source configured.")})
        except ProviderError as exc:
            return _j({"status": "provider_error", "category": kind, "game": game,
                       "reason": str(exc)})

    _accuracy_rules = (
        "Accuracy rules: do not invent game modes, maps, locations, weapons, items, "
        "attachments, damage values, cooldowns, controls, mechanics, patch details, "
        "or platform requirements. If a detail is uncertain or may vary by version, "
        "say so plainly and omit the specific claim. Prefer broadly applicable advice "
        "over unsupported game-specific details. Never present generic battle-royale "
        "advice as a verified fact about this game. Do not fabricate citations or sources."
    )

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
        return unavailable("game events", game, region)

    @mcp.tool()
    def get_game_guides(game: str, topic: str, skill_level: str = "beginner") -> str:
        """Generate a conservative game guide without unsupported mechanics."""
        if not game.strip() or not topic.strip():
            return _j({"error": "game and topic are required"})
        return ai_generate(
            f"Create a {skill_level}-level guide for {game} about {topic}. "
            "Separate general gameplay advice from game-specific facts. "
            + _accuracy_rules,
            "auto")

    @mcp.tool()
    def get_game_strategies(game: str, mode: str = "ranked",
                            play_style: str = "balanced") -> str:
        """Generate conservative strategies tailored to mode and play style."""
        if not game.strip():
            return _j({"error": "game is required"})
        return ai_generate(
            f"Suggest practical strategies for {game}, mode {mode}, play style {play_style}. "
            "If the requested mode is not confirmed to exist in the game, state that "
            "rather than assuming it exists. Separate general tactics from verified "
            "game-specific mechanics. " + _accuracy_rules,
            "auto")

    @mcp.tool()
    def get_game_recommendations(platform: str = "Android",
                                 genres: str = "action,adventure",
                                 budget: str = "free") -> str:
        """Suggest games based on platform, genres and budget; availability must be checked."""
        return ai_generate(f"Recommend games for platform {platform}, genres {genres}, budget {budget}. "
                           "Do not claim current store availability or pricing without verification. "
                           "If pricing is uncertain, label it as unverified.", "auto")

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
        """Generate practical, accuracy-conscious gaming tips."""
        if not game.strip():
            return _j({"error": "game is required"})
        return ai_generate(
            f"Give {skill_level} tips for {game}, situation: {situation}. "
            "Prioritize practical fundamentals. Do not assume a map, mode, item, "
            "weapon, or mechanic exists unless certain; mention uncertainty instead. "
            + _accuracy_rules,
            "auto")
