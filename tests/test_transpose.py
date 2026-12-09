from __future__ import annotations

import os
import shutil
import tempfile
import unittest
from pathlib import Path

from scoreshift.catalog import scan
from scoreshift.transpose import choose_shift, first_key, transpose_abc

SOURCE = Path(os.environ.get("SCORESHIFT_SOURCE", "/data/source"))


class ShiftTests(unittest.TestCase):
    def test_g_to_c_chooses_a_comfortable_octave(self) -> None:
        shift, _ = choose_shift("G", [67, 69, 71, 74])
        self.assertIn(shift, {-7, 5})

    def test_eb_to_c(self) -> None:
        shift, _ = choose_shift("Eb")
        self.assertEqual(shift % 12, 9 % 12)


@unittest.skipUnless(shutil.which("abc2abc"), "abc2abc not installed")
@unittest.skipUnless(SOURCE.is_dir(), f"source directory not available: {SOURCE}")
class TransposeTests(unittest.TestCase):
    def test_transpose_known_piece_to_c(self) -> None:
        piece = next(p for p in scan(SOURCE) if p.id == "027")
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "out.abc"
            shift, _ = choose_shift(piece.original_key, [67, 69, 71, 74])
            transpose_abc(SOURCE / piece.filename, out, shift)
            self.assertEqual(first_key(out), "C")


if __name__ == "__main__":
    unittest.main()
