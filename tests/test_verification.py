import copy
import csv
from io import StringIO
import json
import unittest
from unittest.mock import Mock, patch
import requests
from claims import Claim
from verification import (DEFAULT_MODEL, Source, VerificationError, _post, collect_sources,
                          error_result, parse_verdict, report_csv, safe_url, verify_claim)


CLAIM = Claim("C001", 2, "Acme reported revenue of $3 billion in 2024.", ("Financial", "Dates"), ("Money",), "Acme annual report. Acme reported revenue of $3 billion in 2024.")
SOURCE = Source("S1", "Acme report", "https://example.org/report")


def verdict(**overrides):
    result = {"status": "Inaccurate", "explanation": "The report states $2 billion for the same year.",
              "correction": "Acme reported revenue of $2 billion in 2024.",
              "entity_matches": True, "timeframe_matches": True, "units_match": True,
              "evidence_sufficient": True, "evidence": [{"source_id": "S1", "summary": "The report lists $2 billion for 2024."}]}
    result.update(overrides)
    return result


def research_response():
    # Synthetic provider response for tests only; never shown as a live result.
    return {"status": "completed", "output": [
        {"type": "web_search_call", "status": "completed", "action": {"type": "search", "queries": ["Acme annual revenue 2024"], "sources": [{"type": "url", "url": SOURCE.url}]}},
        {"type": "message", "content": [{"type": "output_text", "text": "The annual report states $2 billion for 2024.", "annotations": [{"type": "url_citation", "url": SOURCE.url, "title": SOURCE.title}]}]},
    ]}


def judgement_response(value=None):
    return {"status": "completed", "output": [{"type": "message", "content": [{"type": "output_text", "text": json.dumps(value or verdict())}]}]}


class VerificationTests(unittest.TestCase):
    def test_two_stage_live_search_and_structured_verdict(self):
        transport = Mock(side_effect=[research_response(), judgement_response()])
        result = verify_claim(CLAIM, "test-key-not-real", transport=transport)
        self.assertEqual(result.status, "Inaccurate")
        self.assertIn("$2 billion", result.correction)
        self.assertEqual(result.evidence[0].source.url, SOURCE.url)
        self.assertEqual(transport.call_count, 2)
        search, judge = [call.args[0] for call in transport.call_args_list]
        self.assertEqual(search["tool_choice"], "required")
        self.assertTrue(search["tools"][0]["external_web_access"])
        self.assertFalse(search["store"])
        self.assertFalse(judge["store"])
        self.assertIn("2024", search["input"])
        self.assertTrue(judge["text"]["format"]["strict"])
        self.assertNotIn("test-key-not-real", json.dumps(search))
        self.assertNotIn("test-key-not-real", json.dumps(judge))

    def test_missing_key_never_sends_request(self):
        transport = Mock()
        with self.assertRaisesRegex(VerificationError, "API key"):
            verify_claim(CLAIM, "", transport=transport)
        transport.assert_not_called()

    def test_no_completed_search_cannot_be_verified(self):
        response = research_response()
        response["output"] = response["output"][1:]
        with self.assertRaisesRegex(VerificationError, "web search"):
            verify_claim(CLAIM, "test", transport=Mock(return_value=response))

    def test_no_sources_means_insufficient_not_false(self):
        response = research_response()
        response["output"][0]["action"]["sources"] = []
        response["output"][1]["content"][0]["annotations"] = []
        transport = Mock(return_value=response)
        result = verify_claim(CLAIM, "test", transport=transport)
        self.assertEqual(result.status, "Insufficient evidence")
        self.assertEqual(result.correction, "")
        self.assertEqual(transport.call_count, 1)

    def test_invented_source_is_rejected(self):
        with self.assertRaisesRegex(VerificationError, "source"):
            parse_verdict(verdict(evidence=[{"source_id": "S99", "summary": "Invented"}]), [SOURCE], CLAIM, DEFAULT_MODEL, ())

    def test_mismatched_evidence_cannot_support_a_verdict(self):
        for field in ("entity_matches", "timeframe_matches", "units_match", "evidence_sufficient"):
            with self.subTest(field=field):
                result = parse_verdict(verdict(**{field: False}), [SOURCE], CLAIM, DEFAULT_MODEL, ())
                self.assertEqual(result.status, "Insufficient evidence")
                self.assertEqual(result.correction, "")

    def test_false_without_evidence_or_correction_is_rejected(self):
        for data in (verdict(status="False", evidence=[]), verdict(status="False", correction="")):
            result = parse_verdict(data, [SOURCE], CLAIM, DEFAULT_MODEL, ())
            self.assertEqual(result.status, "Insufficient evidence")

    def test_verified_historical_claim_has_no_unneeded_correction(self):
        result = parse_verdict(verdict(status="Verified", explanation="The figure matches the 2024 report."), [SOURCE], CLAIM, DEFAULT_MODEL, ())
        self.assertEqual(result.status, "Verified")
        self.assertEqual(result.correction, "")

    def test_incomplete_refused_or_invalid_json_stays_error(self):
        cases = [
            {"status": "incomplete", "output": []},
            {"status": "completed", "output": [{"type": "message", "content": [{"type": "refusal", "refusal": "Declined"}]}]},
            {"status": "completed", "output": [{"type": "message", "content": [{"type": "output_text", "text": "not json"}]}]},
        ]
        for response in cases:
            with self.subTest(response=response), self.assertRaises(VerificationError):
                verify_claim(CLAIM, "test", transport=Mock(side_effect=[research_response(), response]))

    def test_unsafe_source_urls_removed(self):
        for url in ("javascript:alert(1)", "http://127.0.0.1/private", "https://localhost/a", "https://user:pass@example.org", "file:///private", "https://example.org:9000", "https://example.org/a b"):
            with self.subTest(url=url):
                self.assertIsNone(safe_url(url))
        self.assertEqual(safe_url(SOURCE.url), SOURCE.url)

    def test_duplicate_sources_have_stable_ids(self):
        sources, queries = collect_sources(research_response())
        self.assertEqual(sources, [SOURCE])
        self.assertEqual(queries, ("Acme annual revenue 2024",))

    def test_provider_errors_do_not_disclose_response_or_key(self):
        for code in (401, 403, 429, 500, 302):
            response = Mock(status_code=code, text="secret-provider-response")
            with self.subTest(code=code), patch("verification.requests.post", return_value=response) as post:
                with self.assertRaises(VerificationError) as caught:
                    _post({}, "test-key-not-real")
                self.assertNotIn("secret-provider-response", str(caught.exception))
                self.assertNotIn("test-key-not-real", str(caught.exception))
                self.assertFalse(post.call_args.kwargs["allow_redirects"])

    def test_timeout_is_error_not_a_verdict(self):
        with patch("verification.requests.post", side_effect=requests.Timeout("sensitive")):
            with self.assertRaisesRegex(VerificationError, "timed out"):
                _post({}, "test")

    def test_auth_error_explains_reason_without_echoing_key(self):
        response = Mock(status_code=401)
        response.json.return_value = {"error": {"code": "invalid_api_key", "message": "Incorrect API key: sensitive-key-fragment"}}
        with patch("verification.requests.post", return_value=response), self.assertRaises(VerificationError) as caught:
            _post({}, "test")
        self.assertIn("invalid_api_key", str(caught.exception))
        self.assertNotIn("sensitive-key-fragment", str(caught.exception))

    def test_missing_permissions_are_distinguished_from_invalid_key(self):
        response = Mock(status_code=401)
        response.json.return_value = {"error": {"code": None, "message": "Missing scopes: api.responses.write. secret-fragment"}}
        with patch("verification.requests.post", return_value=response), self.assertRaises(VerificationError) as caught:
            _post({}, "test")
        self.assertIn("missing required API permissions", str(caught.exception))
        self.assertNotIn("secret-fragment", str(caught.exception))

    def test_report_retains_unchecked_rows(self):
        other = Claim("C002", 3, "Another statement has 25 units.", (), (), "")
        result = error_result(CLAIM, "Connection failed.", DEFAULT_MODEL)
        rows = list(csv.DictReader(StringIO(report_csv([CLAIM, other], {CLAIM.id: result}))))
        self.assertEqual(len(rows), 2)
        self.assertTrue(all(row["Status"] == "Not checked" for row in rows))
        self.assertEqual(rows[0]["Explanation"], "Connection failed.")


if __name__ == "__main__":
    unittest.main()
