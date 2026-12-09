from __future__ import annotations

import os
import unittest
from pathlib import Path

from scoreshift.catalog import scan, summary

SOURCE = Path(os.environ.get("SCORESHIFT_SOURCE", "/data/source"))


@unittest.skipUnless(SOURCE.is_dir(), f"source directory not available: {SOURCE}")
class CatalogTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.pieces = scan(SOURCE)

    def test_corpus_size(self) -> None:
        self.assertEqual(len(self.pieces), 346)

    def test_complexity_distribution(self) -> None:
        counts = summary(self.pieces)["complexity"]
        self.assertEqual(counts, {1: 69, 2: 166, 3: 75, 4: 31, 5: 5})

    def test_no_minor_keys_in_source(self) -> None:
        minor = [p for p in self.pieces if p.original_key.endswith("m")]
        self.assertEqual(minor, [])

    def test_known_piece(self) -> None:
        piece = next(p for p in self.pieces if p.id == "027")
        self.assertEqual(piece.original_key, "G")
        self.assertEqual(piece.complexity, 2)
        self.assertEqual(piece.layout, "satb")
        self.assertEqual(piece.voices, ["S1V1", "S1V2", "S2V1", "S2V2"])
        self.assertTrue(piece.has_lyrics)


if __name__ == "__main__":
    unittest.main()
