import sys
import types
import unittest
from unittest.mock import MagicMock, patch

import server


class AIProviderTests(unittest.TestCase):
    def _fake_modules(self, openai_module, genai_module):
        google_module = types.ModuleType("google")
        google_module.__path__ = []
        google_module.genai = genai_module
        genai_types = types.ModuleType("google.genai.types")
        genai_types.HttpOptions = MagicMock(return_value=object())
        genai_types.HttpRetryOptions = MagicMock(return_value=object())
        genai_module.types = genai_types
        return {
            "openai": openai_module,
            "google": google_module,
            "google.genai": genai_module,
            "google.genai.types": genai_types,
        }

    def test_auto_uses_gemini_first_when_it_succeeds(self):
        gemini_client = MagicMock()
        gemini_client.models.generate_content.return_value.text = "Gemini response"
        genai_module = types.ModuleType("google.genai")
        genai_module.Client = MagicMock(return_value=gemini_client)

        openai_module = types.ModuleType("openai")
        openai_module.OpenAI = MagicMock()

        with patch.dict(
            "os.environ",
            {"GROQ_API_KEY": "test-groq-key", "GEMINI_API_KEY": "test-gemini-key"},
            clear=True,
        ), patch.dict(sys.modules, self._fake_modules(openai_module, genai_module)):
            result = server._ask_ai_sync("Test prompt", "auto")

        self.assertIn("[AETHER AI | GEMINI |", result)
        self.assertIn("Gemini response", result)
        genai_module.Client.assert_called_once_with(api_key="test-gemini-key", http_options=genai_module.types.HttpOptions.return_value)
        genai_module.types.HttpOptions.assert_called_once_with(
            timeout=15000,
            retry_options=genai_module.types.HttpRetryOptions.return_value,
        )
        genai_module.types.HttpRetryOptions.assert_called_once_with(attempts=1)
        openai_module.OpenAI.assert_not_called()

    def test_auto_falls_back_from_gemini_to_groq(self):
        gemini_client = MagicMock()
        gemini_client.models.generate_content.side_effect = RuntimeError("Gemini unavailable")
        genai_module = types.ModuleType("google.genai")
        genai_module.Client = MagicMock(return_value=gemini_client)

        groq_client = MagicMock()
        groq_client.chat.completions.create.return_value.choices = [
            types.SimpleNamespace(message=types.SimpleNamespace(content="Groq response"))
        ]
        openai_module = types.ModuleType("openai")
        openai_module.OpenAI = MagicMock(return_value=groq_client)

        with patch.dict(
            "os.environ",
            {"GROQ_API_KEY": "test-groq-key", "GEMINI_API_KEY": "test-gemini-key"},
            clear=True,
        ), patch.dict(sys.modules, self._fake_modules(openai_module, genai_module)):
            result = server._ask_ai_sync("Test prompt", "auto")

        self.assertIn("[AETHER AI | GROQ |", result)
        self.assertIn("Groq response", result)
        genai_module.Client.assert_called_once_with(api_key="test-gemini-key", http_options=genai_module.types.HttpOptions.return_value)
        openai_module.OpenAI.assert_called_once()

    def test_auto_groq_uses_groq_first_when_it_succeeds(self):
        groq_client = MagicMock()
        groq_client.chat.completions.create.return_value.choices = [
            types.SimpleNamespace(message=types.SimpleNamespace(content="Groq response"))
        ]
        openai_module = types.ModuleType("openai")
        openai_module.OpenAI = MagicMock(return_value=groq_client)

        gemini_client = MagicMock()
        genai_module = types.ModuleType("google.genai")
        genai_module.Client = MagicMock(return_value=gemini_client)

        with patch.dict(
            "os.environ",
            {"GROQ_API_KEY": "test-groq-key", "GEMINI_API_KEY": "test-gemini-key"},
            clear=True,
        ), patch.dict(sys.modules, self._fake_modules(openai_module, genai_module)):
            result = server._ask_ai_sync("Test prompt", "auto_groq")

        self.assertIn("[AETHER AI | GROQ |", result)
        self.assertIn("Groq response", result)
        openai_module.OpenAI.assert_called_once()
        genai_module.Client.assert_not_called()

    def test_auto_groq_falls_back_from_groq_to_gemini(self):
        groq_client = MagicMock()
        groq_client.chat.completions.create.side_effect = RuntimeError("Groq unavailable")
        openai_module = types.ModuleType("openai")
        openai_module.OpenAI = MagicMock(return_value=groq_client)

        gemini_client = MagicMock()
        gemini_client.models.generate_content.return_value.text = "Gemini response"
        genai_module = types.ModuleType("google.genai")
        genai_module.Client = MagicMock(return_value=gemini_client)

        with patch.dict(
            "os.environ",
            {"GROQ_API_KEY": "test-groq-key", "GEMINI_API_KEY": "test-gemini-key"},
            clear=True,
        ), patch.dict(sys.modules, self._fake_modules(openai_module, genai_module)):
            result = server._ask_ai_sync("Test prompt", "auto_groq")

        self.assertIn("[AETHER AI | GEMINI |", result)
        self.assertIn("Gemini response", result)
        openai_module.OpenAI.assert_called_once()
        genai_module.Client.assert_called_once_with(api_key="test-gemini-key", http_options=genai_module.types.HttpOptions.return_value)

    def test_auto_reports_failure_when_both_providers_fail(self):
        gemini_client = MagicMock()
        gemini_client.models.generate_content.side_effect = RuntimeError("Gemini unavailable")
        genai_module = types.ModuleType("google.genai")
        genai_module.Client = MagicMock(return_value=gemini_client)

        groq_client = MagicMock()
        groq_client.chat.completions.create.side_effect = RuntimeError("Groq unavailable")
        openai_module = types.ModuleType("openai")
        openai_module.OpenAI = MagicMock(return_value=groq_client)

        with patch.dict(
            "os.environ",
            {"GROQ_API_KEY": "test-groq-key", "GEMINI_API_KEY": "test-gemini-key"},
            clear=True,
        ), patch.dict(sys.modules, self._fake_modules(openai_module, genai_module)):
            result = server._ask_ai_sync("Test prompt", "auto")

        self.assertIn("could not generate a response", result)
        self.assertIn("Gemini unavailable", result)
        self.assertIn("Groq unavailable", result)
        self.assertLess(result.index("gemini:"), result.index("groq:"))

    def test_missing_provider_keys_are_reported_without_importing_clients(self):
        with patch.dict("os.environ", {}, clear=True):
            result = server._ask_ai_sync("Test prompt", "auto")

        self.assertIn("gemini: API key is not configured", result)
        self.assertIn("groq: API key is not configured", result)
        self.assertLess(result.index("gemini:"), result.index("groq:"))

    def test_invalid_provider_and_empty_prompt_are_rejected(self):
        self.assertIn("Please provide a prompt", server._ask_ai_sync("   "))
        self.assertIn("Invalid provider", server._ask_ai_sync("Test prompt", "unknown"))


if __name__ == "__main__":
    unittest.main()
