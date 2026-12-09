"""The major-key circle used by the library and the practice app."""

from __future__ import annotations

# Clockwise from C. Enharmonic spellings are chosen for conventional piano
# reading: F-sharp rather than G-flat, D-flat rather than C-sharp.
CIRCLE_OF_FIFTHS = ["C", "G", "D", "A", "E", "B", "F#", "Db", "Ab", "Eb", "Bb", "F"]

KEY_SLUGS = {
    "C": "c-major",
    "G": "g-major",
    "D": "d-major",
    "A": "a-major",
    "E": "e-major",
    "B": "b-major",
    "F#": "f-sharp-major",
    "Db": "d-flat-major",
    "Ab": "a-flat-major",
    "Eb": "e-flat-major",
    "Bb": "b-flat-major",
    "F": "f-major",
}


def key_slug(key: str) -> str:
    return KEY_SLUGS[key]


def key_label(slug: str) -> str:
    for label, value in KEY_SLUGS.items():
        if value == slug:
            return label
    raise KeyError(slug)
