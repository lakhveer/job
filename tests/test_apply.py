import os
import unittest
from unittest.mock import patch

from src.apply import _candidate, _greenhouse_job_id


class GreenhouseAdapterTests(unittest.TestCase):
    def test_parses_supported_greenhouse_urls(self):
        self.assertEqual(
            _greenhouse_job_id("https://boards.greenhouse.io/acme/jobs/12345"),
            ("acme", "12345"),
        )
        self.assertEqual(
            _greenhouse_job_id("https://job-boards.greenhouse.io/acme/jobs/987"),
            ("acme", "987"),
        )

    def test_rejects_non_greenhouse_urls(self):
        self.assertIsNone(_greenhouse_job_id("https://jobs.lever.co/acme/123"))
        self.assertIsNone(_greenhouse_job_id("http://boards.greenhouse.io/acme/jobs/123"))
        self.assertIsNone(_greenhouse_job_id("https://boards.greenhouse.io.evil.test/acme/jobs/123"))

    def test_requires_candidate_profile(self):
        with patch.dict(os.environ, {"CANDIDATE_PROFILE_JSON": ""}):
            with self.assertRaisesRegex(RuntimeError, "CANDIDATE_PROFILE_JSON"):
                _candidate()

    def test_rejects_missing_or_placeholder_candidate_fields(self):
        with patch.dict(os.environ, {"CANDIDATE_PROFILE_JSON": '{"first_name":"A","last_name":"B"}'}):
            with self.assertRaisesRegex(RuntimeError, "email"):
                _candidate()
        with patch.dict(os.environ, {"CANDIDATE_PROFILE_JSON": '{"first_name":"[First name]","last_name":"B","email":"a@example.com"}'}):
            with self.assertRaisesRegex(RuntimeError, "placeholder"):
                _candidate()


if __name__ == "__main__":
    unittest.main()
