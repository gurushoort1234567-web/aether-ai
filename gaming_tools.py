"""Gaming information and AI-guidance tools."""
import json
from urllib.parse import urlparse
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
            "game events": f'{game_name} {context} official in-game events schedule event rewards',
            "device requirements": f'{game_name} {context} minimum recommended device requirements RAM OS processor official',
            "gaming tournaments": f'{game_name} esports tournament {context} schedule registration results',
            "esports news": f'{game_name} esports news {context} team roster players tournament',
        }
        return searches.get(kind, f'{game_name} {kind} {context} official latest')

    def _is_relevant_result(item, game, kind=""):
        title = str(item.get("title") or "").lower()
        content = str(item.get("content") or "").lower()
        url = str(item.get("url") or "").lower()
        text = title + " " + content + " " + url
        game_name = game.strip().lower()

        aliases = {
            "bgmi": ("battlegrounds mobile india",),
            "battlegrounds mobile india": ("battlegrounds mobile india",),
            "pubg mobile": ("pubg mobile", "playerunknown's battlegrounds mobile"),
            "pubgm": ("pubg mobile", "pubgm"),
            "free fire": ("free fire", "garena free fire"),
            "minecraft": ("minecraft",),
            "call of duty mobile": ("call of duty mobile", "cod mobile"),
            "cod mobile": ("call of duty mobile", "cod mobile"),
            "fortnite": ("fortnite",),
            "genshin impact": ("genshin impact",),
        }

        if game_name in {"gaming", "all", "esports"}:
            return any(term in text for term in (
                "gaming", "esports", "video game", "video games",
                "game tournament", "game developer"
            ))

        if game_name in {"bgmi", "battlegrounds mobile india"}:
            unrelated_markers = (
                "bgmibd.com",
                "bangladesh",
                "dhaka",
                "garment",
                "textile",
                "buying house",
                "merchandising",
                "fashion design",
                "work study",
            )
            if any(marker in text for marker in unrelated_markers):
                return False

            # Keep BGMI game updates focused on actual patch and version information.
            if kind == "game updates":
                update_terms = (
                    "patch notes", "patch update", "game update",
                    "version", "maintenance", "hotfix",
                    "release notes", "update rollout", "update available",
                )
                unrelated_update_terms = (
                    "roster", "lineup", "player transfer",
                    "esports roster", "team signs", "mentor role",
                )
                has_game_identity = (
                    "battlegrounds mobile india" in text
                    or bool(__import__("re").search(r"\bbgmi\b", text))
                )
                return (
                    has_game_identity
                    and any(term in text for term in update_terms)
                    and not any(term in text for term in unrelated_update_terms)
                )

            # Keep BGMI game events focused on actual event information.
            if kind == "game events":
                from urllib.parse import urlparse
                import re
                host = (urlparse(url).hostname or "").lower()

                if "/knowledge/" in url or host == "tavily.com" or host.endswith(".tavily.com"):
                    return False

                # BGMI AIR is a separate product; do not mix its events with BGMI.
                if re.search(r"\bbgmi\s*air\b", text):
                    return False

                has_game_identity = (
                    "battlegrounds mobile india" in text
                    or bool(re.search(r"\bbgmi\b", text))
                )
                event_terms = (
                    "event", "events", "festival", "prize path",
                    "mission", "missions", "seasonal", "in-game event",
                    "popularity battle", "crazy weekend",
                )
                detail_terms = (
                    "schedule", "reward", "rewards", "prize",
                    "december", "january", "starts", "ends",
                    "available", "until", "runs",
                    "announcement", "announced", "launch",
                    "launched", "celebration", "battle period",
                )

                return (
                    has_game_identity
                    and any(term in text for term in event_terms)
                    and any(term in text for term in detail_terms)
                )

            # Keep BGMI news focused on articles specifically about BGMI.
            if kind in {"news", "gaming news", "gaming_news"}:
                import re
                from urllib.parse import urlparse

                host = (urlparse(url).hostname or "").lower()
                social_domains = (
                    "facebook.com", "instagram.com", "x.com",
                    "twitter.com", "tiktok.com", "threads.net",
                )
                if any(host == domain or host.endswith("." + domain)
                       for domain in social_domains):
                    return False

                if "/knowledge/" in url or "tavily.com/knowledge/" in url:
                    return False

                return (
                    "battlegrounds mobile india" in text
                    or bool(re.search(r"\bbgmi\b", text))
                )

            # Other BGMI tools retain the full game identity check.
            return "battlegrounds mobile india" in text

        accepted_names = aliases.get(game_name, (game_name,))
        return any(name in text for name in accepted_names if name)

    def _is_platform_relevant(item, platform):
        text = " ".join(
            str(item.get(field) or "")
            for field in ("title", "content", "url")
        ).lower()

        platform = platform.strip().lower()
        if platform == "android":
            other_markers = ("ios", "iphone", "ipad", "app store", "apple app store")
            selected_markers = ("android", "google play", "play store")
        elif platform in {"ios", "iphone", "ipad"}:
            other_markers = ("android", "google play", "play store")
            selected_markers = ("ios", "iphone", "ipad", "app store", "apple app store")
        else:
            return True

        has_other = any(term in text for term in other_markers)
        has_selected = any(term in text for term in selected_markers)
        return not has_other or has_selected

    def _classify_source(item, game):
        from urllib.parse import urlparse

        host = urlparse(str(item.get("url") or "")).hostname or ""
        host = host.lower().removeprefix("www.")

        official_domains = {
            "bgmi": ("battlegroundsmobileindia.com", "krafton.com", "krafton.in"),
            "battlegrounds mobile india": ("battlegroundsmobileindia.com", "krafton.com", "krafton.in"),
            "pubg mobile": ("pubgmobile.com", "pubg.com", "krafton.com"),
            "pubgm": ("pubgmobile.com", "pubg.com", "krafton.com"),
            "free fire": ("ff.garena.com", "garena.com"),
            "minecraft": ("minecraft.net", "mojang.com"),
            "call of duty mobile": ("callofduty.com", "activision.com"),
            "cod mobile": ("callofduty.com", "activision.com"),
            "fortnite": ("fortnite.com", "epicgames.com"),
            "genshin impact": ("genshin.hoyoverse.com", "hoyoverse.com"),
        }

        news_media_domains = (
            "ndtv.com",
            "indiatimes.com",
            "hindustantimes.com",
            "ign.com",
            "gamespot.com",
            "pcgamer.com",
            "polygon.com",
            "eurogamer.net",
            "dexerto.com",
            "esportsinsider.com",
            "talkesport.com",
            "esports.net",
            "theverge.com",
            "reuters.com",
            "apnews.com",
            "bbc.com",
        )

        community_domains = (
            "reddit.com",
            "steamcommunity.com",
            "discord.com",
            "discord.gg",
            "gamefaqs.gamespot.com",
        )

        def matches(domain):
            return host == domain or host.endswith("." + domain)

        game_key = game.strip().lower()
        trusted_domains = official_domains.get(game_key, ())

        if any(matches(domain) for domain in trusted_domains):
            label = "OFFICIAL"
        elif any(matches(domain) for domain in community_domains):
            label = "COMMUNITY"
        elif any(matches(domain) for domain in news_media_domains):
            label = "NEWS_MEDIA"
        else:
            label = "UNVERIFIED"

        return {
            "source_label": label,
            "source_domain": host or "unknown",
        }

    def _classify_event_status(item, source_label):
        from datetime import date, datetime
        import re

        source_text = "\n".join(
            str(item.get(key) or "")
            for key in ("title", "content", "snippet", "description", "raw_content")
        )
        text = source_text.lower()

        not_launched_phrases = (
            "not launched yet", "has not launched", "not yet launched",
            "not yet live", "not live yet", "wait for the event to go live",
            "hasn't launched", "isn't live", "not started yet",
        )

        if any(phrase in text for phrase in not_launched_phrases):
            if source_label == "OFFICIAL":
                return {"event_status": "NOT_LAUNCHED"}
            return {
                "event_status": "UNCONFIRMED",
                "event_status_note": (
                    "A non-official source reports that the event has not launched yet."
                ),
            }

        if source_label != "OFFICIAL":
            return {"event_status": "UNCONFIRMED"}

        negative_live_phrases = (
            "not live now", "is not live", "isn't live",
            "not currently live", "no longer live",
            "not live at this time",
        )
        if any(phrase in text for phrase in negative_live_phrases):
            return {"event_status": "UNCONFIRMED"}

        date_pattern = (
            r"([A-Z][a-z]+\s+\d{1,2}(?:,\s+\d{4})?)"
            r"\s*(?:–|—|-|\bto\b)\s*"
            r"([A-Z][a-z]+\s+\d{1,2},\s+\d{4})"
        )

        def extract_event_name(prefix):
            lines = [line.strip() for line in prefix.splitlines() if line.strip()]
            ignored = ("availability:", "registration:", "battle period:")
            generic = {"events", "event", "availability"}

            for line in reversed(lines):
                if line.lower().startswith(ignored):
                    continue

                if line.startswith(">"):
                    if "battle period:" in line.lower():
                        continue
                    continue

                if line.startswith("#"):
                    candidate = re.sub(r"^#+\s*", "", line).strip()
                else:
                    candidate = re.sub(r"^[-*•]\s*", "", line)

                candidate = re.sub(r"\s+", " ", candidate)
                candidate = candidate.strip(" ():-–—")

                if " - " in candidate:
                    candidate = candidate.rsplit(" - ", 1)[-1].strip()

                candidate = candidate.strip(" ():-–—")
                if candidate and candidate.lower() not in generic:
                    return candidate

            return "Unknown event"

        date_ranges = []
        today = date.today()
        for match in re.finditer(date_pattern, source_text):
            try:
                end_date = datetime.strptime(match.group(2), "%B %d, %Y").date()
                first_text = match.group(1)
                if "," in first_text:
                    start_date = datetime.strptime(first_text, "%B %d, %Y").date()
                else:
                    start_date = datetime.strptime(
                        f"{first_text}, {end_date.year}", "%B %d, %Y"
                    ).date()
            except ValueError:
                continue

            if end_date < start_date:
                continue

            if today < start_date:
                status = "UPCOMING_CONFIRMED"
            elif today <= end_date:
                status = "LIVE_CONFIRMED"
            else:
                status = "EXPIRED"

            date_ranges.append({
                "event_name": extract_event_name(source_text[:match.start()]),
                "start_date": start_date.isoformat(),
                "end_date": end_date.isoformat(),
                "event_status": status,
            })

        range_spans = [
            match.span() for match in re.finditer(date_pattern, source_text)
        ]
        single_date_pattern = (
            r"(?<![\w])([A-Z][a-z]+\s+\d{1,2},\s+\d{4})"
            r"(?!\s*(?:–|—|-|\bto\b))"
        )
        for match in re.finditer(single_date_pattern, source_text):
            if any(start <= match.start() < end for start, end in range_spans):
                continue
            try:
                event_date = datetime.strptime(
                    match.group(1), "%B %d, %Y"
                ).date()
            except ValueError:
                continue
            if today < event_date:
                status = "UPCOMING_CONFIRMED"
            elif today == event_date:
                status = "LIVE_CONFIRMED"
            else:
                status = "EXPIRED"
            date_ranges.append({
                "event_name": extract_event_name(source_text[:match.start()]),
                "start_date": event_date.isoformat(),
                "end_date": event_date.isoformat(),
                "event_status": status,
            })

        if len(date_ranges) == 1:
            return {
                "event_status": date_ranges[0]["event_status"],
                "event_date_ranges": date_ranges,
            }

        if len(date_ranges) > 1:
            return {
                "event_status": "MULTIPLE_EVENTS",
                "event_date_ranges": date_ranges,
                "event_status_note": (
                    "This official source contains multiple event date ranges; "
                    "check each event separately."
                ),
            }

        live_phrases = (
            "is now live", "now live", "event is live",
            "went live", "has gone live", "live now", "available now",
        )
        if any(phrase in text for phrase in live_phrases):
            return {"event_status": "LIVE_CONFIRMED"}

        upcoming_phrases = (
            "upcoming event", "scheduled to start", "will start on",
            "starts on", "begins on", "announced for",
        )
        if any(phrase in text for phrase in upcoming_phrases):
            return {"event_status": "UPCOMING_CONFIRMED"}

        return {"event_status": "UNCONFIRMED"}

    def unavailable(kind, game, detail=""):
        try:
            query = _search_terms(kind, game, detail)
            time_range = None if kind in {"device requirements", "game updates"} else "week"
            topic = "general" if kind == "device requirements" else "news"
            result = tavily_search(query, 5, topic, time_range)

            if (
                kind == "game updates"
                and game.strip().lower() in {"bgmi", "battlegrounds mobile india"}
                and result.get("status") == "ok"
            ):
                from urllib.parse import urlparse

                current_results = result.get("results") or []
                has_official = any(
                    (urlparse(str(item.get("url") or "")).hostname or "")
                    .lower().removeprefix("www.") == "battlegroundsmobileindia.com"
                    for item in current_results
                    if isinstance(item, dict)
                )

                if not has_official:
                    official_query = (
                        'site:battlegroundsmobileindia.com/en/news/ '
                        '"BGMI" "Patch Notes"'
                    )
                    official_result = tavily_search(
                        official_query, 5, "general", None
                    )
                    if official_result.get("status") == "ok":
                        result["results"] = current_results + (
                            official_result.get("results") or []
                        )

            # BGMI events: search official BGMI and KRAFTON sources
            # when the general search does not return an official result.
            if (
                kind == "game events"
                and game.strip().lower() in {"bgmi", "battlegrounds mobile india"}
                and result.get("status") == "ok"
            ):
                from urllib.parse import urlparse

                current_results = result.get("results") or []
                official_hosts = {
                    "battlegroundsmobileindia.com",
                    "krafton.com",
                    "krafton.in",
                }

                def is_official_event_source(item):
                    host = (
                        urlparse(str(item.get("url") or "")).hostname or ""
                    ).lower().removeprefix("www.")
                    return any(
                        host == domain or host.endswith("." + domain)
                        for domain in official_hosts
                    )

                official_queries = (
                    'site:battlegroundsmobileindia.com '
                    '"Battlegrounds Mobile India" event festival rewards',
                    '("Battlegrounds Mobile India" OR BGMI) '
                    'event announcement site:krafton.com OR site:krafton.in',
                )

                seen_urls = {
                    str(item.get("url") or "").strip().lower()
                    for item in current_results
                    if isinstance(item, dict) and item.get("url")
                }

                for official_query in official_queries:
                    official_result = tavily_search(
                        official_query, 5, "general", None
                    )
                    if official_result.get("status") != "ok":
                        continue

                    for item in official_result.get("results") or []:
                        if not isinstance(item, dict):
                            continue
                        url = str(item.get("url") or "").strip().lower()
                        if not url or url in seen_urls:
                            continue
                        seen_urls.add(url)
                        current_results.append(item)

                result["results"] = current_results

            if result.get("status") == "ok":
                results = result.get("results") or []
                relevant = []
                for item in results:
                    if not isinstance(item, dict):
                        continue
                    if not _is_relevant_result(item, game, kind):
                        continue
                    if (
                        kind == "device requirements"
                        and not _is_platform_relevant(item, detail)
                    ):
                        continue

                    labelled_item = dict(item)
                    source_info = _classify_source(item, game)
                    labelled_item.update(source_info)

                    if kind == "game events":
                        labelled_item.update(
                            _classify_event_status(item, source_info["source_label"])
                        )

                    relevant.append(labelled_item)

                result.update({
                    "category": kind,
                    "game": game,
                    "results": relevant,
                    "filtered_out": len(results) - len(relevant)
                })

                # Do not retain Tavily's unfiltered answer for BGMI updates or events.
                if kind in {"game updates", "game events"} and game.strip().lower() in {
                    "bgmi", "battlegrounds mobile india"
                }:
                    result.pop("answer", None)

                if not relevant:
                    result["status"] = "no_relevant_results"
                    result["reason"] = (
                        "No search results passed the game relevance check. "
                        "No facts are inferred."
                    )

                return _j(result)

            return _j({
                "status": "unavailable",
                "category": kind,
                "game": game,
                "detail": detail,
                "reason": result.get(
                    "reason", "No live gaming source configured."
                )
            })

        except ProviderError as exc:
            return _j({
                "status": "provider_error",
                "category": kind,
                "game": game,
                "reason": str(exc)
            })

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
        if not isinstance(game, str) or not game.strip():
            return _j({"error": "game is required"})
        return unavailable("game events", game.strip(), region)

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
        for field, value in (
            ("platform", platform),
            ("genres", genres),
            ("budget", budget),
        ):
            if not isinstance(value, str) or not value.strip():
                return _j({"error": f"{field} is required"})

        platform = platform.strip()
        genres = genres.strip()
        budget = budget.strip()

        return ai_generate(f"Recommend games for platform {platform}, genres {genres}, budget {budget}. "
                           "Do not claim current store availability or pricing without verification. "
                           "If pricing is uncertain, label it as unverified.", "auto")

    @mcp.tool()
    def get_game_requirements(game: str, platform: str = "Android") -> str:
        """Search for published game device requirements via Tavily."""
        if not isinstance(game, str) or not game.strip():
            return _j({"error": "game is required"})
        if not isinstance(platform, str) or not platform.strip():
            return _j({"error": "platform is required"})

        game = game.strip()
        platform = platform.strip()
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
