"""Objective difficulty scoring from the written ABC.

Score contributions:
- written accidentals: 1 for one use, 2 for multiple or any double accidental
- dynamics: 1 if present
- ornaments: 1 if present
- rhythm: 1 for quavers, 2 for semiquavers, 3 for tuplets/irregular groups

Only accidentals written in the music are counted; the key signature is
ignored, so a piece in F major is not penalised for its built-in B-flat.
Lyrics and directives are not examined.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from .rhythm import RhythmProfile

BAND_LABELS = {
    1: "Introductory",
    2: "Easy",
    3: "Moderate",
    4: "Hard",
    5: "Very hard",
}

_DYNAMIC_NAMES = (
    "pppp",
    "ppp",
    "pp",
    "mp",
    "mf",
    "ff",
    "fff",
    "ffff",
    "sfz",
    "sf",
    "fp",
    "fz",
    "p",
    "f",
)

_ORNAMENT_NAMES = (
    "trill",
    "trill(",
    "trill)",
    "mordent",
    "mordent(",
    "mordent)",
    "turn",
    "turn(",
    "turn)",
    "pralltriller",
    "upperMordent",
    "lowerMordent",
)

_ACCIDENTAL_RE = re.compile(r"(?P<acc>[\^_=]+)(?P<note>[A-Ga-g])")


@dataclass
class DifficultyScore:
    accidental_count: int
    accidental_points: int
    dynamic_points: int
    ornament_points: int
    rhythm_points: int
    total: int
    band: int
    band_label: str


def _band(total: int) -> int:
    if total <= 1:
        return 1
    if total == 2:
        return 2
    if total == 3:
        return 3
    if total == 4:
        return 4
    return 5


def score(text: str, rhythm: RhythmProfile) -> DifficultyScore:
    accidental_count = 0
    has_double = False
    has_dynamics = False
    has_ornaments = False

    for raw_line in text.splitlines():
        if not raw_line.strip().startswith("[V:"):
            continue
        line = raw_line
        if any(f"!{name}!" in line for name in _DYNAMIC_NAMES):
            has_dynamics = True
        if any(f"!{name}!" in line for name in _ORNAMENT_NAMES) or "{" in line:
            has_ornaments = True

        clean = re.sub(r"^\[V:[^\]]*\]", "", line)
        clean = re.sub(r"![^!]*!", "", clean)
        clean = re.sub(r"%[^\n]*", "", clean)
        clean = re.sub(r'"[^"]*"', "", clean)
        for match in _ACCIDENTAL_RE.finditer(clean):
            accidental = match.group("acc")
            accidental_count += 1
            if "^^" in accidental or "__" in accidental:
                has_double = True

    accidental_points = 0
    if has_double or accidental_count >= 2:
        accidental_points = 2
    elif accidental_count == 1:
        accidental_points = 1

    dynamic_points = 1 if has_dynamics else 0
    ornament_points = 1 if has_ornaments else 0

    shortest = rhythm.shortest_note
    if rhythm.has_tuplets:
        rhythm_points = 3
    elif shortest is not None and shortest <= 0.25:
        rhythm_points = 2
    elif shortest is not None and shortest <= 0.5:
        rhythm_points = 1
    else:
        rhythm_points = 0

    total = (
        accidental_points
        + dynamic_points
        + ornament_points
        + rhythm_points
    )
    band = _band(total)
    return DifficultyScore(
        accidental_count=accidental_count,
        accidental_points=accidental_points,
        dynamic_points=dynamic_points,
        ornament_points=ornament_points,
        rhythm_points=rhythm_points,
        total=total,
        band=band,
        band_label=BAND_LABELS[band],
    )
