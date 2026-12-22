import os
import unittest
from unittest.mock import patch

from api_clients import ProviderError
from daily_briefing_runner import get_topics, build_briefing, split_message


class DailyBriefingRunnerTests(unittest.TestCase):

    def test_default_topics(self):
        with patch.dict(os.environ, {}, clear=True):
            self.assertEqual(
                get_topics(),
                ["finance", "gaming", "technology", "important news"],
            )

    def test_custom_topics_maximum_five(self):
        with patch.dict(os.environ, {
            "AETHER_BRIEFING_TOPICS": "finance,gaming,tech,news,sports,crypto"
        }):
            self.assertEqual(len(get_topics()), 5)

    @patch("daily_briefing_runner.tavily_search")
    def test_successful_briefing(self, mock_search):
        mock_search.return_value = {
            "status": "ok",
            "answer": "ਅੱਜ ਦੀਆਂ ਮੁੱਖ ਖ਼ਬਰਾਂ",
            "results": [{
                "title": "Test News",
                "url": "https://example.com/news",
            }],
        }
        result = build_briefing(["gaming"])
        self.assertIn("Gaming", result)
        self.assertIn("Test News", result)
        self.assertIn("https://example.com/news", result)
        self.assertIn("IST", result)

    @patch("daily_briefing_runner.tavily_search")
    def test_unavailable_source(self, mock_search):
        mock_search.return_value = {
            "status": "unavailable",
            "reason": "API unavailable",
        }
        result = build_briefing(["finance"])
        self.assertIn("ਕੋਈ ਵੀ topic", result)

    @patch("daily_briefing_runner.tavily_search")
    def test_provider_error_handling(self, mock_search):
        mock_search.side_effect = ProviderError("temporary failure")
        result = build_briefing(["gaming"])
        self.assertIn("temporary failure", result)

    def test_message_splitting(self):
        for size, expected in [(1, 1), (4096, 1), (4097, 2), (9000, 3)]:
            chunks = split_message("x" * size)
            self.assertEqual(len(chunks), expected)
            self.assertTrue(all(len(chunk) <= 4096 for chunk in chunks))


    @patch("daily_briefing_runner.send_telegram_message")
    @patch("daily_briefing_runner.tavily_search")
    def test_successful_runner_delivery(self, mock_search, mock_send):
        mock_search.return_value = {
            "status": "ok",
            "answer": "Test briefing",
            "results": [],
        }
        mock_send.return_value = {"status": "ok", "message_id": 42}

        with patch.dict(os.environ, {
            "AETHER_BRIEFING_TOPICS": "gaming"
        }):
            from daily_briefing_runner import run_daily_briefing
            self.assertEqual(run_daily_briefing(), 0)

        mock_send.assert_called_once()

    @patch("daily_briefing_runner.send_telegram_message")
    @patch("daily_briefing_runner.tavily_search")
    def test_failed_runner_delivery(self, mock_search, mock_send):
        mock_search.return_value = {
            "status": "ok",
            "answer": "Test briefing",
            "results": [],
        }
        mock_send.return_value = {
            "status": "error",
            "reason": "Test delivery failure",
        }

        with patch.dict(os.environ, {
            "AETHER_BRIEFING_TOPICS": "gaming"
        }):
            from daily_briefing_runner import run_daily_briefing
            self.assertEqual(run_daily_briefing(), 1)

        mock_send.assert_called_once()


if __name__ == "__main__":
    unittest.main()
