import unittest

from reelskit.integrations.tokens import TokenError, env_var_for, load_token, redact


class TokenTests(unittest.TestCase):
    def test_variable_name(self) -> None:
        self.assertEqual(env_var_for("webhook"), "REELS_WEBHOOK_TOKEN")
        self.assertEqual(env_var_for("my-hook"), "REELS_MY_HOOK_TOKEN")

    def test_missing_token_names_the_variable(self) -> None:
        with self.assertRaisesRegex(TokenError, "REELS_WEBHOOK_TOKEN"):
            load_token("webhook", environ={})

    def test_short_token_is_rejected_without_showing_it(self) -> None:
        with self.assertRaises(TokenError) as caught:
            load_token("webhook", environ={"REELS_WEBHOOK_TOKEN": "tiny-value"})
        self.assertNotIn("tiny-value", str(caught.exception))

    def test_value_is_hidden_in_repr_and_redacted_text(self) -> None:
        value = "example-1234567890abcdef"
        token = load_token("webhook", environ={"REELS_WEBHOOK_TOKEN": value})
        self.assertNotIn(value, repr(token))
        self.assertEqual(redact(f"log: {value}", [token]), "log: <webhook:hidden>")


if __name__ == "__main__":
    unittest.main()
