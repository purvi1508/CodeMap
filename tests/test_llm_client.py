import unittest
from unittest.mock import patch

from src.ai.llm_client import create_llm


class TestLLMClient(unittest.TestCase):

    @patch("src.ai.llm_client.ChatOpenAI")
    def test_openai_default(self, mock_llm):

        with patch.dict("os.environ", {
            "OPENAI_API_KEY": "test-openai-key"
        }, clear=True):

            create_llm()

            mock_llm.assert_called_once_with(
                model="gpt-5.1",
                base_url=None,
                api_key="test-openai-key",
                default_headers={},
                temperature=0,
            )

    @patch("src.ai.llm_client.ChatOpenAI")
    def test_groq(self, mock_llm):
        with patch.dict("os.environ", {
            "LLM_PROVIDER": "groq",
            "LLM_MODEL": "openai/gpt-oss-120b",
            "GROQ_API_KEY": "test-groq-key",
        }, clear=True):

            create_llm()

            mock_llm.assert_called_once_with(
                model="openai/gpt-oss-120b",
                base_url="https://api.groq.com/openai/v1",
                api_key="test-groq-key",
                temperature=0,
            )

    @patch("src.ai.llm_client.ChatOpenAI")
    def test_groq(self, mock_llm):

        with patch.dict("os.environ", {
            "LLM_PROVIDER": "groq",
            "LLM_MODEL": "openai/gpt-oss-120b",
            "GROQ_API_KEY": "test-groq-key",
        }, clear=True):

            create_llm()

            mock_llm.assert_called_once_with(
                model="openai/gpt-oss-120b",
                base_url="https://api.groq.com/openai/v1",
                api_key="test-groq-key",
                temperature=0,
                max_retries=0,
            )

    @patch("src.ai.llm_client.ChatOpenAI")
    def test_custom_endpoint(self, mock_llm):
        with patch.dict("os.environ", {
            "LLM_PROVIDER": "openai",
            "LLM_MODEL": "custom-model",
            "LLM_BASE_URL": "https://example.com/v1",
            "OPENAI_API_KEY": "test-key",
            "LLM_DEFAULT_HEADERS": '{"X-Test": "value"}',
        }, clear=True):

            create_llm()

            mock_llm.assert_called_once_with(
                model="custom-model",
                base_url="https://example.com/v1",
                api_key="test-key",
                default_headers={"X-Test": "value"},
                temperature=0,
            )

    def test_missing_groq_key(self):
        with patch.dict("os.environ", {
            "LLM_PROVIDER": "groq",
        }, clear=True):

            with self.assertRaises(ValueError):
                create_llm()

    def test_missing_grok_key(self):
        with patch.dict("os.environ", {
            "LLM_PROVIDER": "grok",
        }, clear=True):

            with self.assertRaises(ValueError):
                create_llm()

    def test_unsupported_provider(self):
        with patch.dict("os.environ", {
            "LLM_PROVIDER": "invalid",
        }, clear=True):

            with self.assertRaises(ValueError):
                create_llm()


if __name__ == "__main__":
    unittest.main()