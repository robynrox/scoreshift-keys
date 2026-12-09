from __future__ import annotations

import os
import unittest
from pathlib import Path

from scoreshift.catalog import scan
from scoreshift.pilot import PILOT_IDS, slugify

SOURCE = Path(os.environ.get("SCORESHIFT_SOURCE", "/data/source"))


class SlugTests(unittest.TestCase):
    def test_slugify(self) -> None:
        self.assertEqual(slugify("Blessed Jesus at Thy Word"), "blessed-jesus-at-thy-word")
        self.assertEqual(slugify("Jesus, Lover of My Soul!"), "jesus-lover-of-my-soul")
        self.assertEqual(slugify("  "), "piece")


@unittest.skipUnless(SOURCE.is_dir(), f"source directory not available: {SOURCE}")
class PilotSelectionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.pieces = {piece.id: piece for piece in scan(SOURCE)}

    def test_ten_unique_ids_per_level(self) -> None:
        for level, ids in PILOT_IDS.items():
            self.assertEqual(len(ids), 10)
            self.assertEqual(len(set(ids)), 10)

    def test_preferred_pieces_match_level_and_layout(self) -> None:
        for level, ids in PILOT_IDS.items():
            for piece_id in ids:
                self.assertIn(piece_id, self.pieces)
                piece = self.pieces[piece_id]
                self.assertEqual(piece.complexity, level)
                self.assertEqual(piece.layout, "satb")
                self.assertNotEqual(piece.meter, "none")


if __name__ == "__main__":
    unittest.main()
