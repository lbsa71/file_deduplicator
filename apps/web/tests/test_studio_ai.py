import json
import unittest

import httpx
from photoflow_web.studio_ai import eligible, request_suggestion, validate

SUGGESTION = {
    "category": "blank",
    "confidence": "high",
    "people": "none",
    "reason": "Blank image",
    "date": None,
    "tags": [],
}


class AiTests(unittest.TestCase):
    def reply(self):
        return {
            "object": "response",
            "id": "resp_fake",
            "status": "completed",
            "error": None,
            "model": "gpt-5.4-mini-2026-03-17",
            "output": [
                {
                    "type": "message",
                    "role": "assistant",
                    "status": "completed",
                    "content": [
                        {"type": "output_text", "text": json.dumps(SUGGESTION)}
                    ],
                }
            ],
        }

    def call(self, body, status=200):
        def send(req):
            self.assertEqual(str(req.url), "https://api.openai.com/v1/responses")
            self.assertEqual(req.headers["Authorization"], "Bearer synthetic")
            payload = json.loads(req.content)
            self.assertIs(payload["store"], False)
            self.assertTrue(payload["text"]["format"]["strict"])
            self.assertEqual(
                payload["input"][0]["content"][0]["image_url"],
                "data:image/jpeg;base64,YWJj",
            )
            return httpx.Response(status, json=body)

        return request_suggestion(
            b"abc", "synthetic", transport=httpx.MockTransport(send)
        )

    def test_strict_output_and_minimal_request(self):
        self.assertEqual(self.call(self.reply()), SUGGESTION)
        for key, value in (
            ("role", "user"),
            ("type", "reasoning"),
            ("status", "incomplete"),
            ("content", [{"type": "refusal", "refusal": "No"}]),
        ):
            reply = self.reply()
            reply["output"][0][key] = value
            with self.assertRaises(ValueError):
                self.call(reply)
        with self.assertRaises(ValueError):
            self.call(self.reply(), 401)
        for key, value in (
            ("status", "incomplete"),
            ("model", "other"),
            ("output", []),
            ("error", {}),
        ):
            with self.assertRaises(ValueError):
                self.call({**self.reply(), key: value})

    def test_unknown_people_conflicting_fields_and_uncertainty_never_auto_archive(self):
        for key, value in (
            ("people", False),
            ("confidence", 99),
            ("category", "trash"),
            ("date", "2022-02-31"),
            ("tags", [""]),
            ("extra", "x"),
            ("reason", None),
        ):
            with self.assertRaises(ValueError):
                validate({**SUGGESTION, key: value})
        self.assertTrue(eligible(SUGGESTION))
        for key, value in (
            ("people", "uncertain"),
            ("people", "present"),
            ("confidence", "low"),
            ("category", "document"),
            ("date", "2021"),
            ("category", "photo"),
        ):
            self.assertFalse(eligible({**SUGGESTION, key: value}))

    def test_isolated_helper_accepts_only_small_previews_and_sanitizes_errors(self):
        from unittest.mock import Mock

        from fastapi.testclient import TestClient
        from photoflow_web.studio_ai import MAX_BYTES, helper_app

        analyze = Mock(return_value=SUGGESTION)
        client = TestClient(helper_app(analyze))
        self.addCleanup(client.close)
        headers = {"Content-Type": "image/jpeg"}
        self.assertEqual(
            client.post("/analyze", content=b"input", headers=headers).status_code, 400
        )
        self.assertEqual(
            client.post(
                "/analyze", content=b"\xff\xd8" + b"X" * MAX_BYTES, headers=headers
            ).status_code,
            413,
        )
        analyze.assert_not_called()
        jpeg = b"\xff\xd8frame"
        self.assertEqual(
            client.post("/analyze", content=jpeg, headers=headers).json(), SUGGESTION
        )
        analyze.assert_called_once_with(jpeg)
        analyze.side_effect = ValueError("provider text")
        resp = client.post("/analyze", content=jpeg, headers=headers)
        self.assertEqual(resp.status_code, 502)
        self.assertNotIn("provider text", resp.text)
