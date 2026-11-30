"""Synthetic credentials only; no provider calls or real keys."""
import unittest
from configure_ai import key_input_error
from finance.ai_insights import GeminiInsights, valid_api_key


class KeyConfigurationTests(unittest.TestCase):
    def test_printable_header_credentials_are_accepted_consistently(self):
        for key in ('synthetic_key_123', 'synthetic.token:with+punctuation/123='):
            self.assertTrue(valid_api_key(key))
            self.assertIsNone(key_input_error(key))
            self.assertTrue(GeminiInsights(key, 'example-model').ready)

    def test_unsafe_or_invalid_values_are_rejected(self):
        for key in ('', 'short', 'synthetic key 123', 'synthetic\r\nHeader: value',
                    'synthetic\x00key123', 'syntheticékey123', 'a' * 4097, None):
            self.assertFalse(valid_api_key(key))
            self.assertFalse(GeminiInsights(key, 'example-model').ready)

    def test_copy_mistakes_have_safe_diagnostics(self):
        for key in ('https://example.com/key', 'GEMINI_API_KEY=example',
                    '"synthetic_key_123"', 'Personal Finance Platform'):
            message = key_input_error(key)
            self.assertTrue(message)
            self.assertNotIn(key, message)
