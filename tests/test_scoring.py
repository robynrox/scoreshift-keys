from __future__ import annotations

import unittest

from scoreshift.rhythm import profile
from scoreshift.scoring import score


def make(body: str, length: str = "1/4") -> str:
    return f"X:1\nM:4/4\nL:{length}\nK:C\n[V:S1] {body}\n"


class AccidentalTests(unittest.TestCase):
    def test_no_accidentals(self) -> None:
        result = score(make("C D E F |"), profile(make("C D E F |")))
        self.assertEqual(result.accidental_points, 0)

    def test_single_accidental(self) -> None:
        text = make("C ^D E F |")
        result = score(text, profile(text))
        self.assertEqual(result.accidental_count, 1)
        self.assertEqual(result.accidental_points, 1)

    def test_multiple_accidentals(self) -> None:
        text = make("C ^D _E F |")
        result = score(text, profile(text))
        self.assertEqual(result.accidental_count, 2)
        self.assertEqual(result.accidental_points, 2)

    def test_repeated_accidental_counts_as_multiple_uses(self) -> None:
        text = make("C ^D E ^D | C ^D E ^D |")
        result = score(text, profile(text))
        self.assertEqual(result.accidental_count, 4)
        self.assertEqual(result.accidental_points, 2)

    def test_double_accidental(self) -> None:
        text = make("C ^^D E F |")
        result = score(text, profile(text))
        self.assertEqual(result.accidental_points, 2)


class DynamicOrnamentTests(unittest.TestCase):
    def test_dynamic(self) -> None:
        text = make("!mf! C D E F |")
        result = score(text, profile(text))
        self.assertEqual(result.dynamic_points, 1)

    def test_ornament(self) -> None:
        text = make("!trill! C D E F |")
        result = score(text, profile(text))
        self.assertEqual(result.ornament_points, 1)

    def test_grace_notes(self) -> None:
        text = make("{C}D E F G |")
        result = score(text, profile(text))
        self.assertEqual(result.ornament_points, 1)


class RhythmPointTests(unittest.TestCase):
    def test_quavers(self) -> None:
        text = make("C D E F/ G/ A/ B/ |")
        result = score(text, profile(text))
        self.assertEqual(result.rhythm_points, 1)

    def test_semiquavers(self) -> None:
        text = make("C D E F/4 G/4 A/4 B/4 |")
        result = score(text, profile(text))
        self.assertEqual(result.rhythm_points, 2)

    def test_tuplets(self) -> None:
        text = make("(3 C D E (3 F G A |", length="1/8")
        result = score(text, profile(text))
        self.assertEqual(result.rhythm_points, 3)

    def test_total_and_band(self) -> None:
        text = make("!mf! C ^D E F/ G/ A/ B/ |")
        result = score(text, profile(text))
        self.assertEqual(result.total, 3)
        self.assertEqual(result.band, 3)


if __name__ == "__main__":
    unittest.main()
