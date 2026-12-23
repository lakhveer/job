from __future__ import annotations

import json
from io import BytesIO
import os
import unittest
from unittest.mock import MagicMock, patch
from urllib.error import HTTPError
from urllib.parse import parse_qs

from src.application_events import handle_application_result
from src.telegram import send_test_notification


class TelegramApplicationNotificationTests(unittest.TestCase):
    def setUp(self):
        self.env = patch.dict(os.environ, {
            "TELEGRAM_BOT_TOKEN": "unit-test-token",
            "TELEGRAM_CHAT_ID": "8820951296",
        })
        self.env.start()
        self.addCleanup(self.env.stop)

    @patch("src.telegram.urlopen")
    def test_explicit_test_notification_is_clearly_labelled(self, mock_urlopen):
        response = MagicMock()
        response.__enter__.return_value.read.return_value = json.dumps({
            "ok": True, "result": {"message_id": 124}
        }).encode()
        mock_urlopen.return_value = response

        self.assertTrue(send_test_notification())
        payload = parse_qs(mock_urlopen.call_args.args[0].data.decode())
        self.assertIn("TEST", payload["text"][0])
        self.assertIn("No job application was submitted", payload["text"][0])

    @patch("src.telegram.urlopen")
    def test_submitted_application_sends_message_with_job_link(self, mock_urlopen):
        response = MagicMock()
        response.__enter__.return_value.read.return_value = json.dumps({
            "ok": True, "result": {"message_id": 123}
        }).encode()
        mock_urlopen.return_value = response

        sent = handle_application_result(
            status="submitted",
            company="Example & Co",
            role="Senior Backend Engineer",
            job_url="https://example.com/jobs/123",
            applied_at="2026-12-23T10:00:00Z",
        )

        self.assertTrue(sent)
        request = mock_urlopen.call_args.args[0]
        payload = parse_qs(request.data.decode())
        self.assertEqual(payload["chat_id"], ["8820951296"])
        self.assertIn("Example &amp; Co", payload["text"][0])
        self.assertIn("https://example.com/jobs/123", payload["text"][0])
        self.assertEqual(payload["parse_mode"], ["HTML"])

    @patch("src.telegram.urlopen")
    def test_non_submitted_status_does_not_send(self, mock_urlopen):
        sent = handle_application_result(
            status="unknown",
            company="Example",
            role="Engineer",
            job_url="https://example.com/jobs/123",
            applied_at="2026-12-23T10:00:00Z",
        )
        self.assertFalse(sent)
        mock_urlopen.assert_not_called()

    @patch.dict(os.environ, {"TELEGRAM_BOT_TOKEN": "", "TELEGRAM_CHAT_ID": ""})
    def test_missing_secrets_fail_closed(self):
        with self.assertRaisesRegex(RuntimeError, "must be configured"):
            handle_application_result(
                status="submitted",
                company="Example",
                role="Engineer",
                job_url="https://example.com/jobs/123",
                applied_at="2026-12-23T10:00:00Z",
            )

    @patch("src.telegram.urlopen")
    def test_non_https_job_url_is_rejected(self, mock_urlopen):
        with self.assertRaisesRegex(ValueError, "HTTPS"):
            handle_application_result(
                status="submitted",
                company="Example",
                role="Engineer",
                job_url="http://example.com/jobs/123",
                applied_at="2026-12-23T10:00:00Z",
            )
        mock_urlopen.assert_not_called()

    @patch("src.telegram.urlopen")
    def test_telegram_api_rejection_raises_error(self, mock_urlopen):
        response = MagicMock()
        response.__enter__.return_value.read.return_value = json.dumps({
            "ok": False, "description": "chat not found"
        }).encode()
        mock_urlopen.return_value = response

        with self.assertRaisesRegex(RuntimeError, "rejected"):
            handle_application_result(
                status="submitted",
                company="Example",
                role="Engineer",
                job_url="https://example.com/jobs/123",
                applied_at="2026-12-23T10:00:00Z",
            )


    @patch("src.telegram.urlopen")
    def test_http_403_includes_telegram_reason_without_exposing_token(self, mock_urlopen):
        mock_urlopen.side_effect = HTTPError(
            "https://api.telegram.org/botSECRET_TOKEN/sendMessage",
            403,
            "Forbidden",
            {},
            BytesIO(b'{"ok":false,"description":"bot was blocked by the user"}'),
        )

        with self.assertRaisesRegex(
            RuntimeError, "403 Forbidden.*bot was blocked by the user"
        ) as raised:
            send_test_notification()

        self.assertNotIn("SECRET_TOKEN", str(raised.exception))
        self.assertIn("send /start", str(raised.exception))

    @patch.dict(os.environ, {
        "TELEGRAM_BOT_TOKEN": "8820951296:unit-test-secret",
        "TELEGRAM_CHAT_ID": "8820951296",
    })
    @patch("src.telegram.urlopen")
    def test_chat_id_cannot_be_bot_own_id(self, mock_urlopen):
        with self.assertRaisesRegex(
            RuntimeError, "cannot be the bot's own ID"
        ):
            send_test_notification()

        mock_urlopen.assert_not_called()


if __name__ == "__main__":
    unittest.main()
