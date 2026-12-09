"""Rhythmic difficulty profile for an ABC piece.

The primary measure is the shortest note value used. Tuplets are treated as a
separate top difficulty because they introduce irregular subdivisions.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

LEVEL_LABELS = {
    1: "Crotchets and longer",
    2: "Quavers",
    3: "Semiquavers",
    4: "Tuplets / irregular groups",
}


@dataclass
class RhythmProfile:
    shortest_note: float | None
    shortest_note_name: str
    level: int
    label: str
    has_tuplets: bool
    has_dotted: bool


def _default_length(text: str) -> float:
    match = re.search(r"^L:\s*(\d+)/(\d+)", text, re.M)
    if not match:
        return 1.0
    numerator, denominator = map(int, match.groups())
    return 4.0 * numerator / denominator


def _note_name(shortest: float | None) -> str:
    if shortest is None:
        return "unknown"
    if shortest >= 4:
        return "semibreve or longer"
    if shortest >= 2:
        return "minim"
    if shortest >= 1:
        return "crotchet"
    if shortest >= 0.5:
        return "quaver"
    if shortest >= 0.25:
        return "semiquaver"
    return "demisemiquaver or shorter"


def profile(text: str) -> RhythmProfile:
    default = _default_length(text)
    shortest: float | None = None
    has_tuplets = False
    has_dotted = False

    for raw_line in text.splitlines():
        if not raw_line.strip().startswith("[V:"):
            continue
        line = re.sub(r"^\[V:[^\]]*\]", "", raw_line)
        if re.search(r"\(\s*[2356789]", line):
            has_tuplets = True
        line = re.sub(r"![^!]*!", "", line)
        line = re.sub(r"%[^\n]*", "", line)
        line = re.sub(r'"[^"]*"', "", line)
        line = re.sub(r"\[[^\]]*\]", "", line)  # chords are not in SATB voices

        for match in re.finditer(
            r"(?P<acc>[\^_=]*)(?P<note>[A-Ga-g])(?P<oct>[,']*)"
            r"(?P<len>(?:\d+)?(?:/(?:\d*)?)?)(?P<dots>\.*)",
            line,
        ):
            length = match.group("len") or ""
            if "/" in length:
                before, after = length.split("/", 1)
                numerator = int(before) if before else 1
                denominator = int(after) if after else 2
                multiplier = numerator / denominator
            elif length:
                multiplier = float(length)
            else:
                multiplier = 1.0
            duration = default * multiplier
            if match.group("dots"):
                has_dotted = True
            if shortest is None or duration < shortest:
                shortest = duration

    name = _note_name(shortest)
    if shortest is None:
        level = 0
        label = "Unknown rhythm"
    elif shortest >= 1:
        level = 1
        label = LEVEL_LABELS[1]
    elif shortest >= 0.5:
        level = 2
        label = LEVEL_LABELS[2]
    elif shortest >= 0.25:
        level = 3
        label = LEVEL_LABELS[3]
    else:
        level = 4
        label = LEVEL_LABELS[4]
    if has_tuplets:
        level = 4
        label = LEVEL_LABELS[4]

    return RhythmProfile(
        shortest_note=shortest,
        shortest_note_name=name,
        level=level,
        label=label,
        has_tuplets=has_tuplets,
        has_dotted=has_dotted,
    )
