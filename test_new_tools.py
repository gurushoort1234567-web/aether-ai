import json
from unittest.mock import patch
import unittest

from finance_tools import register_finance_tools
from gaming_tools import register_gaming_tools
from intelligence_tools import register_intelligence_tools
from safety_tools import register_safety_tools
from social_media_tools import register_social_tools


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


class NewToolRegistrationTests(unittest.TestCase):
    def setUp(self):
        self.mcp = FakeMCP()
        self.ctx = object()
        self.authenticate_test_profile = lambda ctx: {"user_id": "test-user"}
        register_social_tools(
            self.mcp,
            fake_ai,
            lambda task_id, user_id=None: {"status": "approved_for_next_step"},
            authenticate_request=self.authenticate_test_profile,
        )
        register_finance_tools(self.mcp, fake_ai)
        register_gaming_tools(self.mcp, fake_ai)
        register_intelligence_tools(self.mcp, fake_ai)
        register_safety_tools(
            self.mcp,
            lambda task_id, user_id=None: {"status": "awaiting_approval"},
            lambda request: {"task_id": "test-task", "status": "planned"},
            self.authenticate_test_profile,
        )

    def test_all_52_new_tools_are_registered_once(self):
        expected = {
            "social_account_status", "social_get_profile", "social_get_analytics",
            "social_get_comments", "social_reply_suggest", "social_create_post",
            "social_create_caption", "social_content_calendar", "social_trend_research",
            "social_publish_post", "social_post_ideas", "social_create_content",
            "social_content_research",
            "get_market_status", "get_stock_price", "get_crypto_price", "get_nifty_data",
            "get_market_news", "get_stock_analysis", "get_crypto_analysis",
            "get_portfolio_summary", "get_watchlist", "manage_watchlist",
            "calculate_profit_loss", "calculate_risk_reward", "get_trading_alerts",
            "explain_market_terms",
            "get_gaming_news", "get_game_updates", "get_game_events", "get_game_guides",
            "get_game_strategies", "get_game_recommendations", "get_game_requirements",
            "get_gaming_tournaments", "get_gaming_esports_news", "get_gaming_tips",
            "web_search", "summarize_information", "compare_information", "daily_briefing",
            "set_user_preferences", "get_user_preferences", "create_reminder",
            "get_reminders", "agent_self_check", "agent_suggest_improvement",
            "get_permission_status", "request_action_approval", "get_action_history",
            "cancel_pending_task", "get_system_health",
        }
        self.assertEqual(len(expected), 52)
        self.assertEqual(len(self.mcp.tools), 52)
        self.assertEqual(set(self.mcp.tools), expected)

    def test_every_new_tool_executes_with_a_valid_sample(self):
        samples = {
            "social_account_status": {"platform": "all"},
            "social_get_profile": {"platform": "instagram"},
            "social_get_analytics": {"platform": "youtube"},
            "social_get_comments": {"platform": "youtube"},
            "social_reply_suggest": {"comment": "Nice video!"},
            "social_create_post": {"topic": "learning"},
            "social_create_caption": {"topic": "coding"},
            "social_content_calendar": {"topic": "gaming"},
            "social_trend_research": {"topic": "short videos"},
            "social_publish_post": {"platform": "instagram", "account_id": "acct",
                                    "post_text": "Approved draft", "approval_id": "task-1"},
            "social_post_ideas": {"topic": "technology"},
            "social_create_content": {"topic": "Python basics"},
            "social_content_research": {"topic": "gaming"},
            "get_market_status": {},
            "get_stock_price": {"symbol": "RELIANCE"},
            "get_crypto_price": {"symbol": "BTC"},
            "get_nifty_data": {},
            "get_market_news": {},
            "get_stock_analysis": {"symbol": "RELIANCE"},
            "get_crypto_analysis": {"symbol": "BTC"},
            "get_portfolio_summary": {"holdings_json": '[{"quantity":2,"average_price":100,"current_price":110}]'},
            "get_watchlist": {},
            "manage_watchlist": {"action": "add", "symbol": "NIFTY"},
            "calculate_profit_loss": {"quantity": 2, "buy_price": 100, "sell_price": 120},
            "calculate_risk_reward": {"entry_price": 100, "stop_loss": 95, "target_price": 115},
            "get_trading_alerts": {},
            "explain_market_terms": {"term": "stop loss"},
            "get_gaming_news": {},
            "get_game_updates": {"game": "BGMI"},
            "get_game_events": {"game": "BGMI"},
            "get_game_guides": {"game": "BGMI", "topic": "beginner settings"},
            "get_game_strategies": {"game": "BGMI"},
            "get_game_recommendations": {},
            "get_game_requirements": {"game": "BGMI"},
            "get_gaming_tournaments": {},
            "get_gaming_esports_news": {},
            "get_gaming_tips": {"game": "BGMI"},
            "web_search": {"query": "AETHER AI"},
            "summarize_information": {"text": "AETHER AI project notes"},
            "compare_information": {"item_a": "Option A", "item_b": "Option B"},
            "daily_briefing": {},
            "set_user_preferences": {"key": "language", "value": "Punjabi"},
            "get_user_preferences": {},
            "create_reminder": {"title": "Review project", "due_at": "2027-01-01T10:00:00Z"},
            "get_reminders": {},
            "agent_self_check": {},
            "agent_suggest_improvement": {},
            "get_permission_status": {},
            "request_action_approval": {"action_description": "Review a proposed post"},
            "get_action_history": {},
            "cancel_pending_task": {"task_id": "task-1"},
            "get_system_health": {},
        }
        self.assertEqual(set(samples), set(self.mcp.tools))
        for name, kwargs in samples.items():
            with self.subTest(tool=name):
                if name in {
                    "social_publish_post",
                    "request_action_approval",
                    "get_action_history",
                    "cancel_pending_task",
                }:
                    kwargs["ctx"] = self.ctx
                result = self.mcp.tools[name](**kwargs)
                self.assertIsInstance(result, str)
                self.assertTrue(result.strip())

    def test_social_tools_reject_unsupported_platforms(self):
        result = json.loads(self.mcp.tools["social_get_profile"](platform="facebook"))
        self.assertIn("error", result)
        result = json.loads(self.mcp.tools["social_create_post"](
            topic="test", platform="tiktok"))
        self.assertIn("error", result)

    def test_social_publishing_never_publishes_without_adapter(self):
        result = json.loads(self.mcp.tools["social_publish_post"](
            platform="instagram", account_id="acct", post_text="draft",
            approval_id="task-1", ctx=self.ctx))
        self.assertEqual(result["status"], "blocked")
        self.assertTrue(result["approval_verified"])
        self.assertIn("Nothing was published", result["reason"])

    def test_external_data_tools_fail_closed_without_integrations(self):
        unavailable_result = {
            "status": "unavailable",
            "reason": "TAVILY_API_KEY is not configured."
        }
        with patch("gaming_tools.tavily_search", return_value=unavailable_result), \
             patch("intelligence_tools.tavily_search", return_value=unavailable_result):
            for name, kwargs in (
                ("get_stock_price", {"symbol": "RELIANCE"}),
                ("get_crypto_price", {"symbol": "BTC"}),
                ("get_gaming_news", {}),
                ("web_search", {"query": "test"}),
                ("social_trend_research", {"topic": "test"}),
            ):
                with self.subTest(tool=name):
                    result = json.loads(self.mcp.tools[name](**kwargs))
                    self.assertIn(result["status"], {"unavailable", "partial_unavailable"})

    def test_reminders_are_not_reported_as_scheduled(self):
        result = json.loads(self.mcp.tools["create_reminder"](
            title="Test reminder", due_at="2027-01-01T10:00:00Z"))
        self.assertEqual(result["reminder"]["status"], "recorded_not_scheduled")
        self.assertIn("will not alert", result["warning"])


if __name__ == "__main__":
    unittest.main()
