from __future__ import annotations

import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

from scoreshift.symbolic import normalise_barlines, strip_section_words

XML = """<?xml version="1.0" encoding="utf-8"?>
<score-partwise>
  <part id="P1">
    <measure number="1">
      <barline location="right"><bar-style>light-heavy</bar-style></barline>
    </measure>
    <measure number="2">
      <barline location="right"><bar-style>light-light</bar-style></barline>
    </measure>
  </part>
</score-partwise>
"""


class BarlineTests(unittest.TestCase):
    def test_section_end_and_final(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "score.xml"
            path.write_text(XML, encoding="utf-8")
            normalise_barlines(path)
            root = ET.parse(path).getroot()
            measures = root.findall("./part/measure")
            self.assertEqual(
                measures[0].findtext("./barline/bar-style"), "light-light"
            )
            self.assertEqual(
                measures[1].findtext("./barline/bar-style"), "light-heavy"
            )

    def test_missing_final_barline_is_added(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "score.xml"
            path.write_text(
                """<score-partwise><part id="P1">
                <measure number="1"/>
                </part></score-partwise>""",
                encoding="utf-8",
            )
            normalise_barlines(path)
            root = ET.parse(path).getroot()
            self.assertEqual(
                root.findtext("./part/measure/barline/bar-style"),
                "light-heavy",
            )


class SectionWordTests(unittest.TestCase):
    def test_section_words_are_removed_but_other_directions_remain(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "score.xml"
            path.write_text(
                """<score-partwise><part id="P1"><measure number="1">
                <direction><direction-type><words>Refrain</words></direction-type></direction>
                <direction><direction-type><words>To Refrain</words></direction-type></direction>
                <direction><direction-type><words>rall.</words></direction-type></direction>
                <direction><direction-type><words>Verse 2</words></direction-type></direction>
                <barline location="right"><bar-style>light-light</bar-style></barline>
                </measure></part></score-partwise>""",
                encoding="utf-8",
            )
            strip_section_words(path)
            root = ET.parse(path).getroot()
            words = [w.text for w in root.iter("words")]
            self.assertEqual(words, ["rall."])
            self.assertEqual(
                root.findtext("./part/measure/barline/bar-style"), "light-light"
            )


if __name__ == "__main__":
    unittest.main()
