from __future__ import annotations

import unittest

from src.main import normalize_created_at, sort_jobs


class JobRankingTests(unittest.TestCase):
    def test_mixed_timestamp_types_are_normalized(self):
        self.assertEqual(
            normalize_created_at("2026-12-23T10:00:00Z"),
            "2026-12-23T10:00:00Z",
        )
        self.assertEqual(
            normalize_created_at(1766484000),
            "2025-12-23T10:00:00Z",
        )

    def test_sort_jobs_accepts_integer_and_string_scores_and_dates(self):
        jobs = [
            {"score": "80", "created_at": "2026-12-23T10:00:00Z"},
            {"score": 80, "created_at": 1766484000},
            {"score": 90, "created_at": None},
        ]

        ranked = sort_jobs(jobs)

        self.assertEqual(ranked[0]["score"], 90)
        self.assertEqual(ranked[1]["score"], "80")


if __name__ == "__main__":
    unittest.main()
