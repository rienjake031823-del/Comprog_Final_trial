import tempfile
import unittest
from pathlib import Path
from unittest import mock

from research_pipeline import (
    DatasetError,
    clean_csv,
    filter_rows,
    session_recovery_metrics,
    summarize,
)


class ResearchPipelineTests(unittest.TestCase):
    def write_csv(self, content):
        temporary = tempfile.NamedTemporaryFile(
            mode="w", encoding="utf-8", newline="", delete=False
        )
        temporary.write(content)
        temporary.close()
        self.addCleanup(Path(temporary.name).unlink, missing_ok=True)
        return temporary.name

    def test_rejects_missing_required_columns(self):
        path = self.write_csv(
            "participant_id,session_id,time_seconds\nP01,S01,0\n"
        )
        with self.assertRaisesRegex(DatasetError, "Missing required columns"):
            clean_csv(path)

    def test_cleans_invalid_and_duplicate_rows_and_counts_them(self):
        path = self.write_csv(
            "participant_id,session_id,time_seconds,heart_rate_bpm,activity_phase\n"
            "P01,S01,0,90,exercise\n"
            "P01,S01,60,150,exercise\n"
            "P01,S01,120,148,recovery\n"
            "P01,S01,178,120,recovery\n"
            "p01,s01,178,121,recovery\n"
            "P01,S01,190,300,recovery\n"
            "P01,S01,-1,100,recovery\n"
            "P01,S01,200,100,walking\n"
        )
        rows, report = clean_csv(path)
        self.assertEqual(len(rows), 4)
        self.assertEqual(report["input_rows"], 8)
        self.assertEqual(report["retained_rows"], 4)
        self.assertEqual(report["invalid_rows"], 3)
        self.assertEqual(report["duplicate_rows"], 1)
        self.assertEqual(rows[2]["recovery_elapsed_seconds"], 0)
        self.assertEqual(rows[3]["recovery_elapsed_seconds"], 58)

    def test_hrr60_uses_nearest_measured_value_within_five_seconds(self):
        path = self.write_csv(
            "participant_id,session_id,time_seconds,heart_rate_bpm,activity_phase\n"
            "P01,S01,0,90,exercise\n"
            "P01,S01,60,150,exercise\n"
            "P01,S01,120,148,recovery\n"
            "P01,S01,178,120,recovery\n"
            "P02,S02,0,88,exercise\n"
            "P02,S02,60,145,exercise\n"
            "P02,S02,120,140,recovery\n"
            "P02,S02,175,125,recovery\n"
            "P03,S03,0,80,exercise\n"
            "P03,S03,60,130,exercise\n"
            "P03,S03,120,135,recovery\n"
            "P03,S03,170,121,recovery\n"
        )
        rows, _ = clean_csv(path)
        metrics = session_recovery_metrics(rows)
        self.assertEqual(metrics[0]["hrr60_bpm"], 28)
        self.assertEqual(metrics[1]["hrr60_bpm"], 15)
        self.assertIsNone(metrics[2]["hrr60_bpm"])
        summary = summarize(rows)
        self.assertEqual(summary["hrr60_eligible_sessions"], 2)
        self.assertEqual(summary["hrr60_missing_sessions"], 1)
        self.assertEqual(summary["mean_hrr60_bpm"], 21.5)
        self.assertEqual(summary["phase_summary"]["recovery"]["count"], 6)

    def test_rejects_sessions_without_both_exercise_and_recovery(self):
        path = self.write_csv(
            "participant_id,session_id,time_seconds,heart_rate_bpm,activity_phase\n"
            "P01,S01,0,90,exercise\n"
            "P01,S01,60,130,recovery\n"
            "P02,S02,0,80,rest\n"
            "P02,S02,60,120,recovery\n"
        )
        with self.assertRaisesRegex(DatasetError, "needs measured exercise and recovery"):
            clean_csv(path)

    def test_rejects_recovery_that_starts_before_exercise_ends(self):
        path = self.write_csv(
            "participant_id,session_id,time_seconds,heart_rate_bpm,activity_phase\n"
            "P01,S01,0,90,exercise\n"
            "P01,S01,60,130,recovery\n"
            "P01,S01,90,120,exercise\n"
        )
        with self.assertRaisesRegex(DatasetError, "Recovery must begin after"):
            clean_csv(path)

    def test_participant_filter_and_unknown_participant(self):
        path = self.write_csv(
            "participant_id,session_id,time_seconds,heart_rate_bpm,activity_phase\n"
            "P01,S01,0,90,exercise\n"
            "P01,S01,60,130,recovery\n"
            "P02,S02,0,80,exercise\n"
            "P02,S02,60,120,recovery\n"
        )
        rows, _ = clean_csv(path)
        selected = filter_rows(rows, participant_id="P01")
        self.assertEqual(len(selected), 2)
        self.assertEqual({row["participant_id"] for row in selected}, {"P01"})
        with self.assertRaisesRegex(DatasetError, "Unknown participant"):
            filter_rows(rows, participant_id="missing")

    def test_limits_input_rows(self):
        rows = ["participant_id,session_id,time_seconds,heart_rate_bpm,activity_phase"]
        rows.extend(
            f"P01,S01,{second},100,exercise" for second in range(60)
        )
        rows.append("P01,S01,61,100,recovery")
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "oversize.csv"
            path.write_text("\n".join(rows) + "\n", encoding="utf-8")
            with self.assertRaisesRegex(DatasetError, "limited to"):
                with mock.patch("research_pipeline.MAX_ROWS", 10):
                    clean_csv(path)


if __name__ == "__main__":
    unittest.main()
