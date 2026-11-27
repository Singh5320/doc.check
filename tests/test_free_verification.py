import json
import unittest
from unittest.mock import Mock, patch
import requests
from claims import Claim
from free_verification import verify_free_claim, _post, _gemini, FREE_MODEL
from verification import VerificationError


class FreeVerificationTests(unittest.TestCase):
    def setUp(self):
        self.claim = Claim("C001", 1, "NASA was established in 1958.", ("Dates",), ("year",), "NASA was established in 1958.")
        self.verdict = dict(status="Verified", explanation="The retrieved source supports it.", correction="",
            entity_matches=True, timeframe_matches=True, units_match=True, evidence_sufficient=True,
            evidence=[dict(source_id="S1", summary="The page states the year.")])
        self.search = Mock(return_value={"results": [dict(url="https://example.org/history", title="Test source", raw_content="NASA was established in 1958.")]})

    def run_check(self, verdict=None):
        gen = Mock(side_effect=[{"queries": ["NASA founding year", "NASA official history"]}, verdict or self.verdict])
        result = verify_free_claim(self.claim, "fake-gemini", "fake-tavily", generate=gen, search=self.search)
        return result, gen

    def test_retrieved_evidence_and_bounded_searches(self):
        result, gen = self.run_check()
        self.assertEqual(result.status, "Verified")
        self.assertEqual(len(result.evidence), 1)
        self.assertEqual(self.search.call_count, 2)
        for call in self.search.call_args_list:
            self.assertEqual(call.args[2]["search_depth"], "basic")
            self.assertFalse(call.args[2]["auto_parameters"])
        self.assertIn("retrieved_text", gen.call_args.args[1]["web_research"][0])

    def test_invented_source_rejected(self):
        self.verdict["evidence"][0]["source_id"] = "invented"
        with self.assertRaises(VerificationError):
            self.run_check()

    def test_empty_sources_never_false(self):
        self.search.return_value = {"results": []}
        result, gen = self.run_check()
        self.assertEqual(result.status, "Insufficient evidence")
        self.assertEqual(gen.call_count, 1)

    def test_missing_key_and_bad_plan_do_not_search(self):
        for key in ("", "fake"):
            with self.assertRaises(VerificationError):
                verify_free_claim(self.claim, key, "", search=self.search)
        with self.assertRaises(VerificationError):
            verify_free_claim(self.claim, "fake", "fake", generate=Mock(return_value={"queries": ["x"] * 3}), search=self.search)
        self.search.assert_not_called()

    def test_http_errors_hide_provider_body_and_no_retry(self):
        for status in (400, 401, 403, 429, 432, 500):
            with patch("free_verification.requests.post", return_value=Mock(status_code=status, text="PRIVATE_KEY")) as post:
                with self.assertRaises(VerificationError) as raised:
                    _post("https://example.org", {}, {}, "Tavily")
                self.assertNotIn("PRIVATE_KEY", str(raised.exception))
                post.assert_called_once()
                self.assertFalse(post.call_args.kwargs["allow_redirects"])
        with patch("free_verification.requests.post", side_effect=requests.Timeout("PRIVATE_KEY")):
            with self.assertRaises(VerificationError) as raised:
                _post("https://example.org", {}, {}, "Gemini")
            self.assertNotIn("PRIVATE_KEY", str(raised.exception))

    def test_gemini_payload_and_incomplete_rejection(self):
        response = {"candidates": [{"finishReason": "STOP", "content": {"parts": [{"text": json.dumps({"queries": ["NASA"]})}]}}]}
        with patch("free_verification._post", return_value=response) as post:
            self.assertEqual(_gemini("instructions", {}, {}, "fake", FREE_MODEL), {"queries": ["NASA"]})
            self.assertNotIn("fake", post.call_args.args[0])
            self.assertEqual(post.call_args.args[1]["x-goog-api-key"], "fake")
            self.assertEqual(post.call_args.args[2]["generationConfig"]["responseMimeType"], "application/json")
            response["candidates"][0]["finishReason"] = "MAX_TOKENS"
            with self.assertRaises(VerificationError):
                _gemini("instructions", {}, {}, "fake", FREE_MODEL)


if __name__ == "__main__":
    unittest.main()
