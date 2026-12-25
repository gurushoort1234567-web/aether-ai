import json
import os
import unittest
from unittest.mock import patch

from telegram_notifier import send_telegram_message


class TelegramNotifierTests(unittest.TestCase):

    def test_missing_credentials(self):
        with patch.dict(os.environ, {}, clear=True):
            result = send_telegram_message("Hello")
        self.assertEqual(result["status"], "unavailable")

    def test_empty_message(self):
        result = send_telegram_message("Hello", token="test", chat_id="123")
        result = send_telegram_message("", token="test", chat_id="123")
        self.assertEqual(result["status"], "invalid")

    def test_message_length_limit(self):
        result = send_telegram_message("x" * 4097, token="test", chat_id="123")
        self.assertEqual(result["status"], "invalid")

    @patch("telegram_notifier.urllib.request.urlopen")
    def test_successful_delivery(self, mock_urlopen):
        response = mock_urlopen.return_value.__enter__.return_value
        response.read.return_value = json.dumps({
            "ok": True,
            "result": {"message_id": 42},
        }).encode()
        result = send_telegram_message("Hello", token="secret-token", chat_id="123")
        self.assertEqual(result["status"], "ok")
        self.assertEqual(result["message_id"], 42)

    @patch("telegram_notifier.urllib.request.urlopen")
    def test_api_failure_does_not_leak_token(self, mock_urlopen):
        from urllib.error import HTTPError
        mock_urlopen.side_effect = HTTPError(
            "https://api.telegram.org/botsecret-token/sendMessage",
            401, "Unauthorized", {}, None,
        )
        result = send_telegram_message("Hello", token="secret-token", chat_id="123")
        self.assertEqual(result["status"], "error")
        self.assertNotIn("secret-token", str(result))

    @patch("telegram_notifier.urllib.request.urlopen")
    def test_network_failure_does_not_leak_token(self, mock_urlopen):
        from urllib.error import URLError
        mock_urlopen.side_effect = URLError("connection failed")
        result = send_telegram_message("Hello", token="secret-token", chat_id="123")
        self.assertEqual(result["status"], "error")
        self.assertNotIn("secret-token", str(result))


if __name__ == "__main__":
    unittest.main()
