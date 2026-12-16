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
        return {
            "openai": openai_module,
            "google": google_module,
            "google.genai": genai_module,
        }

    def test_auto_falls_back_from_groq_to_gemini(self):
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
            result = server.ask_ai("Test prompt", "auto")

        self.assertIn("[AETHER AI | GEMINI |", result)
        self.assertIn("Gemini response", result)
        openai_module.OpenAI.assert_called_once()
        genai_module.Client.assert_called_once_with(api_key="test-gemini-key")

    def test_auto_reports_failure_when_both_providers_fail(self):
        groq_client = MagicMock()
        groq_client.chat.completions.create.side_effect = RuntimeError("Groq unavailable")
        openai_module = types.ModuleType("openai")
        openai_module.OpenAI = MagicMock(return_value=groq_client)

        gemini_client = MagicMock()
        gemini_client.models.generate_content.side_effect = RuntimeError("Gemini unavailable")
        genai_module = types.ModuleType("google.genai")
        genai_module.Client = MagicMock(return_value=gemini_client)

        with patch.dict(
            "os.environ",
            {"GROQ_API_KEY": "test-groq-key", "GEMINI_API_KEY": "test-gemini-key"},
            clear=True,
        ), patch.dict(sys.modules, self._fake_modules(openai_module, genai_module)):
            result = server.ask_ai("Test prompt", "auto")

        self.assertIn("could not generate a response", result)
        self.assertIn("Groq unavailable", result)
        self.assertIn("Gemini unavailable", result)

    def test_missing_provider_keys_are_reported_without_importing_clients(self):
        with patch.dict("os.environ", {}, clear=True):
            result = server.ask_ai("Test prompt", "auto")

        self.assertIn("groq: API key is not configured", result)
        self.assertIn("gemini: API key is not configured", result)

    def test_invalid_provider_and_empty_prompt_are_rejected(self):
        self.assertIn("Please provide a prompt", server.ask_ai("   "))
        self.assertIn("Invalid provider", server.ask_ai("Test prompt", "unknown"))


if __name__ == "__main__":
    unittest.main()
