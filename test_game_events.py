"""Controlled tests for BGMI game-event extraction and verification."""
import json
import unittest
from unittest.mock import patch

from gaming_tools import register_gaming_tools


class FakeMCP:
    def __init__(self):
        self.tools = {}

    def tool(self):
        def decorator(func):
            self.tools[func.__name__] = func
            return func
        return decorator


def fake_ai(prompt, provider="auto"):
    return "AI draft response"


class GameEventsTests(unittest.TestCase):
    def setUp(self):
        self.mcp = FakeMCP()
        register_gaming_tools(self.mcp, fake_ai)
        self.get_events = self.mcp.tools["get_game_events"]

    def test_official_date_range_is_extracted(self):
        mocked_results = {
            "status": "ok",
            "results": [{
                "title": "BGMI event schedule",
                "content": "Crystal Ball (December 17, 2026 – January 13, 2027) rewards and event details.",
                "url": "https://www.battlegroundsmobileindia.com/en/news/11408",
            }],
        }
        with patch("gaming_tools.tavily_search", return_value=mocked_results):
            result = json.loads(self.get_events(game="BGMI"))

        event = result["results"][0]
        self.assertEqual(event["event_status"], "LIVE_CONFIRMED")
        self.assertEqual(event["event_date_ranges"][0]["event_name"], "Crystal Ball")
        self.assertEqual(event["event_date_ranges"][0]["start_date"], "2026-12-17")
        self.assertEqual(event["event_date_ranges"][0]["end_date"], "2027-01-13")

    def test_non_official_event_is_unconfirmed(self):
        mocked_results = {
            "status": "ok",
            "results": [{
                "title": "BGMI event schedule",
                "content": "This BGMI event is now live with rewards available.",
                "url": "https://example.com/bgmi-event",
            }],
        }
        with patch("gaming_tools.tavily_search", return_value=mocked_results):
            result = json.loads(self.get_events(game="BGMI"))

        self.assertEqual(result["results"][0]["event_status"], "UNCONFIRMED")

    def test_official_not_launched_event_is_not_launched(self):
        mocked_results = {
            "status": "ok",
            "results": [{
                "title": "Upcoming BGMI event",
                "content": "The event has not launched yet.",
                "url": "https://www.battlegroundsmobileindia.com/en/news/11408",
            }],
        }
        with patch("gaming_tools.tavily_search", return_value=mocked_results):
            result = json.loads(self.get_events(game="BGMI"))

        self.assertEqual(result["results"][0]["event_status"], "NOT_LAUNCHED")

    def test_multiple_official_date_ranges_are_extracted(self):
        mocked_results = {
            "status": "ok",
            "results": [{
                "title": "BGMI events",
                "content": (
                    "Crystal Ball (December 17, 2026 – January 13, 2027)\n"
                    "Chicko's Loot (November 20, 2026 – January 21, 2027)"
                ),
                "url": "https://www.battlegroundsmobileindia.com/en/news/11408",
            }],
        }
        with patch("gaming_tools.tavily_search", return_value=mocked_results):
            result = json.loads(self.get_events(game="BGMI"))

        event = result["results"][0]
        self.assertEqual(event["event_status"], "MULTIPLE_EVENTS")
        self.assertEqual(len(event["event_date_ranges"]), 2)

    def test_empty_game_is_rejected_before_search(self):
        with patch("gaming_tools.tavily_search") as search:
            result = json.loads(self.get_events(game=""))

        self.assertIn("error", result)
        search.assert_not_called()


    def test_whitespace_game_is_rejected_before_search(self):
        with patch("gaming_tools.tavily_search") as search:
            result = json.loads(self.get_events(game="   "))

        self.assertIn("error", result)
        search.assert_not_called()

    def test_upcoming_official_event_is_confirmed(self):
        mocked_results = {
            "status": "ok",
            "results": [{
                "title": "BGMI upcoming event schedule",
                "content": "Winter event (January 1, 2027 – January 31, 2027) rewards.",
                "url": "https://www.battlegroundsmobileindia.com/en/news/11408",
            }],
        }
        with patch("gaming_tools.tavily_search", return_value=mocked_results):
            result = json.loads(self.get_events(game="BGMI"))

        event = result["results"][0]
        self.assertEqual(event["event_date_ranges"][0]["event_status"], "UPCOMING_CONFIRMED")

    def test_expired_official_event_is_marked_expired(self):
        mocked_results = {
            "status": "ok",
            "results": [{
                "title": "BGMI past event schedule",
                "content": "Summer event (January 1, 2025 – January 31, 2025) rewards.",
                "url": "https://www.battlegroundsmobileindia.com/en/news/11408",
            }],
        }
        with patch("gaming_tools.tavily_search", return_value=mocked_results):
            result = json.loads(self.get_events(game="BGMI"))

        event = result["results"][0]
        self.assertEqual(event["event_date_ranges"][0]["event_status"], "EXPIRED")

    def test_reversed_date_range_is_not_extracted(self):
        mocked_results = {
            "status": "ok",
            "results": [{
                "title": "BGMI event schedule",
                "content": "Invalid event (January 31, 2027 – January 1, 2027) rewards.",
                "url": "https://www.battlegroundsmobileindia.com/en/news/11408",
            }],
        }
        with patch("gaming_tools.tavily_search", return_value=mocked_results):
            result = json.loads(self.get_events(game="BGMI"))

        event = result["results"][0]
        self.assertEqual(event["event_status"], "UNCONFIRMED")
        self.assertNotIn("event_date_ranges", event)


    def test_official_fallback_searches_run_even_when_initial_official_result_exists(self):
        initial_results = {
            "status": "ok",
            "results": [{
                "title": "BGMI Crystal Ball event schedule",
                "content": "Crystal Ball event rewards (December 17, 2026 – January 13, 2027).",
                "url": "https://www.battlegroundsmobileindia.com/en/news/11408",
            }],
        }
        fallback_results = {
            "status": "ok",
            "results": [{
                "title": "BGMI Winter Festival event announcement",
                "content": "Winter Festival event rewards (January 1, 2027 – January 31, 2027).",
                "url": "https://www.krafton.com/news/bgmi-winter-event",
            }],
        }
        empty_results = {"status": "ok", "results": []}

        with patch(
            "gaming_tools.tavily_search",
            side_effect=[initial_results, fallback_results, empty_results],
        ) as search:
            result = json.loads(self.get_events(game="BGMI"))

        event_names = [
            event_range["event_name"]
            for item in result["results"]
            for event_range in item.get("event_date_ranges", [])
        ]

        self.assertEqual(search.call_count, 3)
        self.assertTrue(any("Crystal Ball" in name for name in event_names))
        self.assertTrue(any("Winter Festival" in name for name in event_names))


    def test_single_date_official_event_is_extracted(self):
        item = {
            "title": "BGMI event schedule",
            "content": "New Year Fireworks\nDecember 31, 2026 | Erangel & Livik (Theme & Classic), Vikendi.",
            "url": "https://www.battlegroundsmobileindia.com/en/news/11408",
        }
        mocked_results = {"status": "ok", "results": [item]}
        empty_results = {"status": "ok", "results": []}
        with patch(
            "gaming_tools.tavily_search",
            side_effect=[mocked_results, empty_results, empty_results],
        ):
            result = json.loads(self.get_events(game="BGMI"))

        ranges = [
            event_range
            for event in result["results"]
            for event_range in event.get("event_date_ranges", [])
        ]
        fireworks = [
            event for event in ranges
            if "New Year Fireworks" in event.get("event_name", "")
        ]
        self.assertTrue(fireworks, "Single-date New Year Fireworks event was not extracted")
        self.assertEqual(fireworks[0]["start_date"], "2026-12-31")
        self.assertEqual(fireworks[0]["end_date"], "2026-12-31")


    def test_popularity_battle_event_name_is_extracted(self):
        item = {
            "title": "BGMI: BEST FPS Battle Royale",
            "content": (
                "## Popularity Battle\n"
                "> Registration: September 16–26 | "
                "Battle Period: September 27 – October 27, 2026\n"
                "* Lowered entry: player level >=2."
            ),
            "url": "https://www.battlegroundsmobileindia.com/en/news/11066",
        }
        mocked_results = {"status": "ok", "results": [item]}
        empty_results = {"status": "ok", "results": []}
        with patch(
            "gaming_tools.tavily_search",
            side_effect=[mocked_results, empty_results, empty_results],
        ):
            result = json.loads(self.get_events(game="BGMI"))

        ranges = [
            event_range
            for event in result["results"]
            for event_range in event.get("event_date_ranges", [])
        ]
        popularity = [
            event for event in ranges
            if event.get("event_name") == "Popularity Battle"
        ]
        self.assertTrue(popularity, "Popularity Battle event name was not extracted")

    def test_popularity_battle_date_range_is_extracted(self):
        item = {
            "title": "BGMI: BEST FPS Battle Royale",
            "content": (
                "## Popularity Battle\n"
                "> Registration: September 16–26 | "
                "Battle Period: September 27 – October 27, 2026\n"
                "* Lowered entry: player level >=2."
            ),
            "url": "https://www.battlegroundsmobileindia.com/en/news/11066",
        }
        mocked_results = {"status": "ok", "results": [item]}
        empty_results = {"status": "ok", "results": []}
        with patch(
            "gaming_tools.tavily_search",
            side_effect=[mocked_results, empty_results, empty_results],
        ):
            result = json.loads(self.get_events(game="BGMI"))

        ranges = [
            event_range
            for event in result["results"]
            for event_range in event.get("event_date_ranges", [])
        ]
        popularity = [
            event for event in ranges
            if event.get("event_name") == "Popularity Battle"
        ]
        self.assertTrue(popularity, "Popularity Battle date range was not extracted")
        self.assertEqual(popularity[0]["start_date"], "2026-09-27")
        self.assertEqual(popularity[0]["end_date"], "2026-10-27")


if __name__ == "__main__":
    unittest.main()
