from pathlib import Path
import unittest
from streamlit.testing.v1 import AppTest
from unittest.mock import patch
from verification import Verification, VerificationError


class AppTests(unittest.TestCase):
    def test_sample_and_page_switch(self):
        app = AppTest.from_file(str(Path(__file__).resolve().parents[1] / "app.py")).run(timeout=30)
        self.assertFalse(app.exception)
        app.button(key="try_sample").click().run(timeout=30)
        self.assertFalse(app.exception)
        self.assertEqual(app.metric[0].value, "2")
        self.assertIn("Acme", app.text_area[0].value)
        app.selectbox[0].select(2).run(timeout=30)
        self.assertFalse(app.exception)
        self.assertIn("2025", app.text_area[0].value)
        app.button(key="find_claims").click().run(timeout=30)
        self.assertFalse(app.exception)
        self.assertEqual(len(app.session_state.claims), 5)
        self.assertTrue(all(c.status == "Not checked" for c in app.session_state.claims))
        app.selectbox[1].select("Financial").run(timeout=30)
        self.assertFalse(app.exception)
        self.assertTrue(any("25,000" in element.value for element in app.text))
        self.assertFalse(any("12,000" in element.value for element in app.text))
        self.assertTrue(app.button(key="verify_claims").disabled)

    def test_verification_only_on_explicit_click_and_reuses_results(self):
        result = Verification("C001", "Insufficient evidence", "This is a fictional company.", "", (), "2026-11-26T00:00:00+00:00", "test-model", ())
        with patch("verification_ui.verify_claim", return_value=result) as verify:
            app = AppTest.from_file(str(Path(__file__).resolve().parents[1] / "app.py")).run(timeout=30)
            app.radio(key="verification_provider").set_value("OpenAI (paid API)").run(timeout=30)
            app.button(key="try_sample").click().run(timeout=30)
            app.button(key="find_claims").click().run(timeout=30)
            app.text_input(key="session_api_key").input("not-a-real-key").run(timeout=30)
            verify.assert_not_called()
            app.button(key="verify_claims").click().run(timeout=30)
            self.assertFalse(app.exception)
            self.assertEqual(verify.call_count, 1)
            self.assertEqual(app.session_state.verification_results["C001"].status, "Insufficient evidence")
            app.button(key="verify_claims").click().run(timeout=30)
            self.assertEqual(verify.call_count, 1)
            app.button(key="clear_api_key").click().run(timeout=30)
            self.assertEqual(app.text_input(key="session_api_key").value, "")
            self.assertTrue(app.button(key="verify_claims").disabled)
            app.button(key="try_web_sample").click().run(timeout=30)
            self.assertFalse(app.exception)
            self.assertEqual(app.metric[0].value, "1")
            self.assertIn("NASA", app.text_area[0].value)
            self.assertNotIn("verification_results", app.session_state)
            app.button(key="find_claims").click().run(timeout=30)
            self.assertEqual(len(app.session_state.claims), 5)
            self.assertEqual(app.session_state.verification_results, {})

    def test_api_failure_stays_not_checked(self):
        with patch("verification_ui.verify_claim", side_effect=VerificationError("The API key was rejected.")):
            app = AppTest.from_file(str(Path(__file__).resolve().parents[1] / "app.py")).run(timeout=30)
            app.radio(key="verification_provider").set_value("OpenAI (paid API)").run(timeout=30)
            app.button(key="try_sample").click().run(timeout=30)
            app.button(key="find_claims").click().run(timeout=30)
            app.text_input(key="session_api_key").input("not-a-real-key").run(timeout=30)
            app.button(key="verify_claims").click().run(timeout=30)
            self.assertFalse(app.exception)
            self.assertTrue(app.session_state.verification_results["C001"].error)
            self.assertEqual(app.session_state.verification_results["C001"].status, "Not checked")

    def test_free_provider_requires_both_keys_and_routes_correctly(self):
        result = Verification("C001", "Insufficient evidence", "Mocked result.", "", (), "2026-11-27", "test", ())
        with patch("verification_ui.verify_free_claim", return_value=result) as free, patch("verification_ui.verify_claim") as paid:
            app = AppTest.from_file(str(Path(__file__).resolve().parents[1] / "app.py")).run(timeout=30)
            app.button(key="try_web_sample").click().run(timeout=30)
            app.button(key="find_claims").click().run(timeout=30)
            self.assertTrue(app.button(key="verify_claims").disabled)
            app.text_input(key="session_gemini_key").input("fake-gemini").run(timeout=30)
            self.assertTrue(app.button(key="verify_claims").disabled)
            app.text_input(key="session_tavily_key").input("fake-tavily").run(timeout=30)
            self.assertFalse(app.button(key="verify_claims").disabled)
            free.assert_not_called()
            app.button(key="verify_claims").click().run(timeout=30)
            free.assert_called_once()
            paid.assert_not_called()
            self.assertFalse(app.exception)
            app.button(key="verify_claims").click().run(timeout=30)
            self.assertEqual(free.call_count, 1)
            app.button(key="clear_free_keys").click().run(timeout=30)
            self.assertEqual(app.text_input(key="session_gemini_key").value, "")
            self.assertEqual(app.text_input(key="session_tavily_key").value, "")
            self.assertTrue(app.button(key="verify_claims").disabled)
            app.radio(key="verification_provider").set_value("OpenAI (paid API)").run(timeout=30)
            self.assertEqual(app.session_state.verification_results, {})


if __name__ == "__main__":
    unittest.main()
