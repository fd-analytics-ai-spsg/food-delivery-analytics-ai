"""Offline tests: no Google Cloud login or model calls."""
import json
import sys
import unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from tag_reviews import validate_results, tag_batch, classify_texts, PROMPT_PATH

INPUT = [{"text_id": "t1", "comment": "synthetic positive review"},
         {"text_id": "t2", "comment": "synthetic negative review"}]
OUTPUT = [{"text_id": "t2", "sentiment": "negative", "Topic": "food quality"},
          {"text_id": "t1", "sentiment": "positive", "Topic": "delivery"}]


class FakeModels:
    def __init__(self):
        self.batches = []
    def generate_content(self, **kwargs):
        data = json.loads(kwargs["contents"].split("REVIEWS:\n")[-1])
        self.batches.append(data)
        results = [{"text_id": r["text_id"], "sentiment": "neutral", "Topic": "other"}
                   for r in reversed(data)]
        return type("Response", (), {"text": json.dumps(results)})()


class ReviewTests(unittest.TestCase):
    def test_reordered(self):
        self.assertEqual(validate_results(OUTPUT, INPUT)["t1"]["topic"], "delivery")
    def test_duplicate(self):
        with self.assertRaises(ValueError):
            validate_results([OUTPUT[0], OUTPUT[0]], INPUT)
    def test_missing(self):
        with self.assertRaises(ValueError):
            validate_results(OUTPUT[:1], INPUT)
    def test_unknown_id(self):
        with self.assertRaises(ValueError):
            validate_results([OUTPUT[0], dict(OUTPUT[1], text_id="t3")], INPUT)
    def test_bad_topic(self):
        with self.assertRaises(ValueError):
            validate_results([OUTPUT[0], dict(OUTPUT[1], Topic="bad")], INPUT)
    def test_bad_sentiment(self):
        with self.assertRaises(ValueError):
            validate_results([OUTPUT[0], dict(OUTPUT[1], sentiment="mixed")], INPUT)
    def test_team_prompt_exists(self):
        self.assertIn("most relevant", PROMPT_PATH.read_text())
    def test_structured_response(self):
        fake = type("Client", (), {"models": FakeModels()})()
        labels = tag_batch(fake, "test", PROMPT_PATH.read_text(), INPUT)
        self.assertEqual(labels["t1"], {"sentiment": "neutral", "topic": "other"})
    def test_batches(self):
        fake = type("Client", (), {"models": FakeModels()})()
        texts = [f"synthetic {i}" for i in range(294)]
        results = classify_texts(fake, "test", PROMPT_PATH.read_text(), texts)
        self.assertEqual([len(x) for x in fake.models.batches], [25]*11+[19])
        self.assertEqual([r["review_text"] for r in results], texts)
        self.assertEqual(len(results), 294)
        self.assertEqual(len({r["review_text"] for r in results}), 294)


if __name__ == "__main__":
    unittest.main()
