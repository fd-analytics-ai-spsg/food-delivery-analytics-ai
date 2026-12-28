import tempfile
import unittest
from pathlib import Path

from src.create_review_text_embeddings import (
    DIMENSIONS, MODEL, valid_vector, make_row, validated_rows, merge_rows,
    load_checkpoint, save_checkpoint,
)

STAMP = "2026-12-28T00:00:00+00:00"
VECTOR = [0.5] * DIMENSIONS


class CompactEmbeddingTests(unittest.TestCase):
    def test_invalid_vectors(self):
        for values in ([1.0], [0.0] * DIMENSIONS, [float("nan")] * DIMENSIONS,
                       [float("inf")] * DIMENSIONS, [None] * DIMENSIONS):
            self.assertFalse(valid_vector(values))
        self.assertTrue(valid_vector(VECTOR))

    def test_reuse_priority(self):
        legacy = make_row("text", VECTOR, STAMP, "legacy")
        generated = make_row("text", [1.0] * DIMENSIONS, STAMP, "generated")
        additional = make_row("another", VECTOR, STAMP, "generated")
        combined = merge_rows({"text": legacy}, {"text": generated, "another": additional})
        self.assertEqual(combined, {"text": legacy, "another": additional})

    def test_checkpoint_roundtrip(self):
        row = make_row("Exact text!", VECTOR, STAMP, "generated")
        mapping = {"Exact text!": row}
        metadata = {"project": "test", "model": MODEL}
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "out" / "checkpoint.json"
            self.assertEqual(load_checkpoint(path, metadata, set(mapping)), {})
            save_checkpoint(path, metadata, mapping)
            self.assertEqual(load_checkpoint(path, metadata, set(mapping)), mapping)
            with self.assertRaises(ValueError):
                load_checkpoint(path, {"project": "other"}, set(mapping))

    def test_reject_duplicate_and_unknown_texts(self):
        row = make_row("text", VECTOR, STAMP, "legacy")
        with self.assertRaises(ValueError):
            validated_rows([row, row], {"text"})
        with self.assertRaises(ValueError):
            validated_rows([row], {"other"})

    def test_reject_wrong_model_and_timestamp(self):
        row = make_row("text", VECTOR, STAMP, "legacy")
        with self.assertRaises(ValueError):
            validated_rows([{**row, "model": "wrong"}], {"text"})
        with self.assertRaises(ValueError):
            make_row("text", VECTOR, "2026-12-28T00:00:00", "generated")


if __name__ == "__main__":
    unittest.main()
