"""Controlled tests for game device-requirements search and verification."""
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


class GameRequirementsTests(unittest.TestCase):
    def setUp(self):
        self.mcp = FakeMCP()
        register_gaming_tools(self.mcp, fake_ai)
        self.get_requirements = self.mcp.tools["get_game_requirements"]

    def test_android_platform_is_in_search_query(self):
        with patch("gaming_tools.tavily_search", return_value={"status": "unavailable"}) as search:
            self.get_requirements(game="Minecraft", platform="Android")
        self.assertIn("android", search.call_args.args[0].lower())

    def test_ios_platform_is_in_search_query(self):
        with patch("gaming_tools.tavily_search", return_value={"status": "unavailable"}) as search:
            self.get_requirements(game="Minecraft", platform="iOS")
        self.assertIn("ios", search.call_args.args[0].lower())

    def test_empty_game_is_rejected_before_search(self):
        with patch("gaming_tools.tavily_search") as search:
            result = json.loads(self.get_requirements(game="", platform="Android"))
        self.assertIn("error", result)
        search.assert_not_called()

    def test_empty_platform_is_rejected_before_search(self):
        with patch("gaming_tools.tavily_search") as search:
            result = json.loads(self.get_requirements(game="Minecraft", platform=" "))
        self.assertIn("error", result)
        search.assert_not_called()

    def test_android_search_excludes_ios_only_results(self):
        mocked_results = {
            "status": "ok",
            "results": [
                {
                    "title": "Minecraft Android device requirements",
                    "content": "Minecraft Android minimum requirements.",
                    "url": "https://www.minecraft.net/en-us/article/android-requirements",
                },
                {
                    "title": "Minecraft iOS device requirements",
                    "content": "Minecraft iOS minimum requirements.",
                    "url": "https://example.com/minecraft-ios-requirements",
                },
            ],
        }
        with patch("gaming_tools.tavily_search", return_value=mocked_results):
            result = json.loads(self.get_requirements(game="Minecraft", platform="Android"))
        titles = [item["title"] for item in result.get("results", [])]
        self.assertEqual(titles, ["Minecraft Android device requirements"])

    def test_official_and_unverified_sources_are_labelled_separately(self):
        mocked_results = {
            "status": "ok",
            "results": [
                {
                    "title": "Minecraft Android requirements",
                    "content": "Minecraft Android device requirements.",
                    "url": "https://www.minecraft.net/en-us/article/android-requirements",
                },
                {
                    "title": "Minecraft Android requirements guide",
                    "content": "Minecraft Android device requirements guide.",
                    "url": "https://example.com/minecraft-android-guide",
                },
            ],
        }
        with patch("gaming_tools.tavily_search", return_value=mocked_results):
            result = json.loads(self.get_requirements(game="Minecraft", platform="Android"))
        labels = {item["source_domain"]: item["source_label"] for item in result.get("results", [])}
        self.assertEqual(labels.get("minecraft.net"), "OFFICIAL")
        self.assertEqual(labels.get("example.com"), "UNVERIFIED")

    def test_unverified_hardware_specs_are_not_labelled_official(self):
        mocked_results = {
            "status": "ok",
            "results": [
                {
                    "title": "Minecraft Android requirements",
                    "content": "Unofficial guide claims 4 GB RAM and 2 GB storage.",
                    "url": "https://example.com/minecraft-device-specs",
                },
            ],
        }
        with patch("gaming_tools.tavily_search", return_value=mocked_results):
            result = json.loads(self.get_requirements(game="Minecraft", platform="Android"))
        self.assertEqual(result["results"][0]["source_label"], "UNVERIFIED")


if __name__ == "__main__":
    unittest.main()
