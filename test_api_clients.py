import unittest
from unittest.mock import patch

import api_clients


class ApiClientTests(unittest.TestCase):
    @patch.dict("os.environ", {}, clear=True)
    def test_missing_provider_keys_fail_closed(self):
        self.assertEqual(api_clients.coingecko_price("BTC")["status"], "unavailable")
        self.assertEqual(api_clients.indian_stock("RELIANCE")["status"], "unavailable")
        self.assertEqual(api_clients.tavily_search("test")["status"], "unavailable")

    @patch.dict("os.environ", {"COINGECKO_API_KEY": "test-key"}, clear=True)
    @patch("api_clients._request_json")
    def test_coingecko_price_uses_documented_demo_header(self, request_json):
        request_json.return_value = ({
            "bitcoin": {"usd": 65000, "usd_24h_change": 1.2, "last_updated_at": 123}
        }, 200)
        result = api_clients.coingecko_price("BTC", "USD")
        self.assertEqual(result["status"], "ok")
        self.assertEqual(result["price"], 65000)
        headers = request_json.call_args.kwargs["headers"]
        self.assertEqual(headers["x-cg-demo-api-key"], "test-key")

    @patch.dict("os.environ", {"INDIANAPI_KEY": "test-key"}, clear=True)
    @patch("api_clients._request_json")
    def test_indian_stock_quote_parses_nse_price(self, request_json):
        request_json.return_value = ({
            "tickerId": "RELIANCE", "companyName": "Reliance Industries",
            "currentPrice": {"NSE": 1400, "BSE": 1401}, "percentChange": 0.5,
        }, 200)
        result = api_clients.indian_stock("RELIANCE", "NSE")
        self.assertEqual(result["status"], "ok")
        self.assertEqual(result["price"], 1400)
        self.assertIn("x-api-key", request_json.call_args.kwargs["headers"])

    @patch.dict("os.environ", {"TAVILY_API_KEY": "test-key"}, clear=True)
    @patch("api_clients._request_json")
    def test_tavily_search_uses_bearer_auth(self, request_json):
        request_json.return_value = ({
            "answer": "Test answer",
            "results": [{"title": "Example", "url": "https://example.com",
                         "content": "Snippet", "score": 0.9}],
        }, 200)
        result = api_clients.tavily_search("test query", 3, "news", "week")
        self.assertEqual(result["status"], "ok")
        self.assertEqual(len(result["results"]), 1)
        self.assertEqual(request_json.call_args.kwargs["headers"]["Authorization"],
                         "Bearer test-key")


if __name__ == "__main__":
    unittest.main()
