from __future__ import annotations

import os
import shutil
import tempfile
import unittest
from pathlib import Path

from scoreshift.catalog import scan
from scoreshift.lilypond import (
    clean_abc_for_conversion,
    clean_lilypond,
    system_count_for_bars,
)
from scoreshift.render import render_piece

SOURCE = Path(os.environ.get("SCORESHIFT_SOURCE", "/data/source"))
VENDOR = Path(os.environ.get("SCORESHIFT_VENDOR", "/work/vendor"))


class ConversionPreparationTests(unittest.TestCase):
    def test_clean_abc_keeps_staves_and_music(self) -> None:
        text = "\n".join(
            [
                "X:1",
                "T: A Title",
                "C: A Composer",
                "w: some lyrics",
                "%%staves (S1V1 S1V2) | (S2V1 S2V2)",
                "%%pagewidth 21.6cm",
                "%%MIDI program 1 0",
                "K: G % key signature",
                "[V: S1V1] G A B c |",
                "[V: S1V2] D E F G |",
            ]
        )
        cleaned = clean_abc_for_conversion(text)
        self.assertNotIn("A Title", cleaned)
        self.assertNotIn("A Composer", cleaned)
        self.assertNotIn("some lyrics", cleaned)
        self.assertNotIn("%%pagewidth", cleaned)
        self.assertIn("%%staves", cleaned)
        self.assertIn("K: G", cleaned)
        self.assertIn("[V: S1V1] G A B c |", cleaned)

    def test_system_count(self) -> None:
        self.assertEqual(system_count_for_bars(15), 4)
        self.assertEqual(system_count_for_bars(13), 4)
        self.assertEqual(system_count_for_bars(18), 5)
        self.assertEqual(system_count_for_bars(4), 1)


class LilyPondPostProcessingTests(unittest.TestCase):
    def test_clean_lilypond_builds_piano_staff(self) -> None:
        text = r"""
\version "2.24.1"
\header { title = "A Title" composer = "A Composer" }
\paper { paper-width = 21.6\cm }
PartA = \relative c' { c4 d e f }
PartB = \relative c' { c4 d e f }
PartC = \relative c { c4 d e f }
PartD = \relative c { c4 d e f }
\score {
  <<
    \new Staff <<
      \context Voice = "A" { \voiceOne \PartA }
      \context Voice = "B" { \voiceTwo \PartB }
    >>
    \new Staff <<
      \context Voice = "C" { \voiceOne \PartC }
      \context Voice = "D" { \voiceTwo \PartD }
    >>
  >>
  \layout {}
}
"""
        cleaned = clean_lilypond(
            text,
            footer="OH 001 | Level 1 | C major",
            system_count=2,
            staff_size=19,
            key="C",
            meter="4/4",
        )
        self.assertIn("\\new PianoStaff", cleaned)
        self.assertIn("\\voiceOne \\PartA", cleaned)
        self.assertIn("\\voiceTwo \\PartD", cleaned)
        self.assertIn("OH 001 | Level 1 | C major", cleaned)
        self.assertIn("system-count = #2", cleaned)
        self.assertIn("#(set-global-staff-size 19)", cleaned)
        self.assertNotIn("A Title", cleaned)
        self.assertNotIn("A Composer", cleaned)


@unittest.skipUnless(
    shutil.which("lilypond") and (VENDOR / "abc2xml" / "abc2xml.py").exists(),
    "LilyPond or vendored abc2xml not available",
)
@unittest.skipUnless(SOURCE.is_dir(), f"source directory not available: {SOURCE}")
class LilyPondRenderTests(unittest.TestCase):
    def test_render_027_to_one_page(self) -> None:
        piece = next(p for p in scan(SOURCE) if p.id == "027")
        with tempfile.TemporaryDirectory() as tmp:
            result = render_piece(
                SOURCE / piece.filename,
                Path(tmp),
                "027-test",
                make_midi=False,
                renderer="lilypond",
                bars=piece.bars,
                key=piece.original_key,
                meter=piece.meter,
                footer="OH 027 | Level 2 | G major",
            )
            self.assertTrue(result.pdf.exists())
            self.assertEqual(result.page_count, 1)
            self.assertGreater(result.pdf.stat().st_size, 1000)


if __name__ == "__main__":
    unittest.main()
