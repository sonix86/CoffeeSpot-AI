import csv
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from src.cafe_sentiment import ReviewPrediction, read_cafe_ids, read_predictions, summarize_cafes


class CafeSentimentTests(unittest.TestCase):
    def test_duplicate_rows_supply_one_vote_and_small_samples_shrink(self):
        reviews = [
            ReviewPrediction("first", "small", 0.9, "negative", "same-text"),
            ReviewPrediction("copy", "small", 0.7, "negative", "same-text"),
            ReviewPrediction("ref", "large", 0.2, "positive"),
            ReviewPrediction("fresh", "large", 0.2, "positive"),
        ]
        large, small = summarize_cafes(reviews)
        self.assertEqual(large["cafe_id"], "large")
        self.assertEqual(small["review_count"], 2)
        self.assertEqual(small["independent_review_count"], 1)
        self.assertEqual(small["predicted_negative_count"], 2)
        self.assertAlmostEqual(small["mean_negative_probability"], 0.8)
        self.assertAlmostEqual(small["pooled_negative_probability"], 0.4)
        self.assertAlmostEqual(small["shrunk_negative_probability"], 0.8 / 6 + 0.4 * 5 / 6)
        self.assertAlmostEqual(small["evidence_fraction"], 1 / 6)
        self.assertEqual(small["coverage"], "limited")

    def test_coverage_uses_independent_votes_and_missing_stays_unknown(self):
        reviews = [ReviewPrediction(str(i), "observed", 0.1, "positive") for i in range(5)]
        missing, observed = summarize_cafes(reviews, {"observed", "missing"})
        self.assertEqual(observed["coverage"], "available")
        self.assertEqual(observed["evidence_fraction"], 0.5)
        self.assertEqual(missing["coverage"], "missing")
        self.assertEqual(missing["review_count"], 0)
        self.assertEqual(missing["evidence_fraction"], 0)
        self.assertIsNone(missing["shrunk_negative_probability"])
        self.assertIsNone(missing["pooled_negative_probability"])

    def test_group_ids_cannot_collide_with_review_ids(self):
        reviews = [
            ReviewPrediction("first", "place", 0.1, "positive", "group"),
            ReviewPrediction("group", "place", 0.2, "positive"),
        ]
        (summary,) = summarize_cafes(reviews)
        self.assertEqual(summary["independent_review_count"], 2)

    def test_rejects_duplicate_review_ids_and_out_of_scope_cafes(self):
        review = ReviewPrediction("same", "unknown", 0.1, "positive")
        with self.assertRaisesRegex(ValueError, "Repeated review_id"):
            summarize_cafes([review, review])
        with self.assertRaisesRegex(ValueError, "unapproved cafe_id"):
            summarize_cafes([review], {"approved"})

    def test_csv_rejects_invalid_binary_probabilities(self):
        header = "review_id,cafe_id,negative_probability,positive_probability,predicted_sentiment\n"
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "predictions.csv"
            for pair in ("nan,0.1", "0.9,0.9", "-0.3,1.3"):
                with self.subTest(pair=pair):
                    path.write_text(header + f"r1,c1,{pair},positive\n", encoding="utf-8")
                    with self.assertRaisesRegex(ValueError, "probabilities between 0 and 1"):
                        list(read_predictions(path))

    def test_cli_writes_missing_approved_cafe_and_excludes_coffee_retail(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            predictions, cafes, output = (root / name for name in ("input.csv", "cafes.csv", "summary.csv"))
            predictions.write_text(
                "review_id,cafe_id,negative_probability,positive_probability,predicted_sentiment\n",
                encoding="utf-8",
            )
            cafes.write_text("cafe_id,category\nlocation,cafe\nretail,coffee_retail\n", encoding="utf-8")
            self.assertEqual(read_cafe_ids(cafes), {"location"})

            completed = subprocess.run(
                [sys.executable, "-X", "utf8", "-m", "src.cafe_sentiment", str(predictions), str(output),
                 "--cafes", str(cafes)],
                check=True, capture_output=True, encoding="utf-8",
            )
            self.assertIn("Wrote 1 café summaries", completed.stdout)

            with output.open(encoding="utf-8", newline="") as stream:
                (row,) = list(csv.DictReader(stream))
            self.assertEqual(row["cafe_id"], "location")
            self.assertEqual(row["coverage"], "missing")
            self.assertEqual(row["shrunk_negative_probability"], "")

    def test_cli_rejects_external_scope_even_with_approved_cafe_id(self):
        header = "review_id,cafe_id,negative_probability,positive_probability,predicted_sentiment,model_scope\n"
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            predictions, cafes, output = (root / name for name in ("input.csv", "cafes.csv", "summary.csv"))
            predictions.write_text(header + "r1,node/3661835110,0.3,0.7,positive,external_pilot\n", encoding="utf-8")
            cafes.write_text("cafe_id,category\nnode/3661835110,cafe\n", encoding="utf-8")
            command = [sys.executable, "-X", "utf8", "-m", "src.cafe_sentiment", str(predictions), str(output)]

            completed = subprocess.run(command + ["--cafes", str(cafes)], capture_output=True, encoding="utf-8")
            self.assertEqual(completed.returncode, 1)
            self.assertIn("external_pilot predictions", completed.stderr)
            self.assertFalse(output.exists())

            subprocess.run(command, check=True, capture_output=True, encoding="utf-8")
            self.assertTrue(output.exists())

    def test_tashkent_and_legacy_scopes_can_use_approved_cafe_ids(self):
        header = "review_id,cafe_id,negative_probability,positive_probability,predicted_sentiment"
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "predictions.csv"
            for suffix, scope in (("", ""), (",model_scope", ","), (",model_scope", ",tashkent_cafe")):
                with self.subTest(suffix=suffix, scope=scope):
                    path.write_text(header + suffix + "\nr1,c1,0.3,0.7,positive" + scope + "\n", encoding="utf-8")
                    (summary,) = summarize_cafes(read_predictions(path), {"c1"})
                    self.assertEqual(summary["review_count"], 1)
                    self.assertEqual(summary["coverage"], "limited")


if __name__ == "__main__":
    unittest.main()
