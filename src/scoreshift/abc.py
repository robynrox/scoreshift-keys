"""Reading, inspecting and preparing ABC notation."""

from __future__ import annotations

import re
import statistics
from pathlib import Path

from . import config


def read_text(path: Path) -> str:
    """Read an ABC file, tolerating the Latin-1/Windows-1252 bytes in the corpus."""
    data = path.read_bytes()
    for encoding in ("utf-8", "utf-8-sig", "cp1252"):
        try:
            return data.decode(encoding)
        except UnicodeDecodeError:
            continue
    return data.decode("latin-1", errors="replace")


def first_voice_name(text: str) -> str | None:
    match = re.search(r"^V:\s*(\S+)", text, re.M)
    return match.group(1) if match else None


def normalise_key(key: str) -> str:
    """Normalise ABC key spellings such as Cmaj/Cmajor to C."""
    key = key.strip()
    lowered = key.lower()
    for suffix in ("major", "maj"):
        if lowered.endswith(suffix) and len(key) > len(suffix):
            return key[: -len(suffix)]
    return key


def voice_names(text: str) -> list[str]:
    """Return declared voice names in source order."""
    names: list[str] = []
    for match in re.finditer(r"^V:\s*(\S+)", text, re.M):
        name = match.group(1)
        if name not in names:
            names.append(name)
    return names


def music_lines_for_voice(text: str, voice: str) -> list[str]:
    pattern = re.compile(r"^\[V:\s*" + re.escape(voice) + r"\]")
    return [line for line in text.splitlines() if pattern.match(line)]


# Directives that describe the source file's own page layout. We replace these
# with our own, so they are dropped during score preparation.
_LAYOUT_DIRECTIVES = (
    "%%pagewidth",
    "%%pageheight",
    "%%scale",
    "%%staffsep",
    "%%sysstaffsep",
    "%%lineskipfac",
    "%%exprabove",
    "%%measurebox",
    "%%titleformat",
    "%%footer",
    "%%header",
)

# Text-bearing fields and directives. For sight-reading PDFs we show the music,
# not the title, composer or lyrics.
_TEXT_PREFIXES = (
    "T:",
    "C:",
    "S:",
    "w:",
    "W:",
    "%%text",
    "%%center",
    "%%title",
    "%%subtitle",
    "%%composer",
)


def strip_for_score(
    text: str,
    *,
    page_width_cm: float = config.PAGE_WIDTH_CM,
    page_height_cm: float = config.PAGE_HEIGHT_CM,
    scale: float = config.SCORE_SCALE,
    footer: str | None = None,
) -> str:
    """Return ABC suitable for a clean sight-reading score.

    Title, composer, source and lyric lines are removed, as are the source
    file's page-layout directives. Our own A4 layout is inserted immediately
    after the first K: field.
    """
    kept: list[str] = []
    for line in text.splitlines():
        stripped = line.lstrip()
        if stripped.startswith(_TEXT_PREFIXES):
            continue
        if stripped.startswith(_LAYOUT_DIRECTIVES):
            continue
        kept.append(line)

    layout = [
        f"%%pagewidth {page_width_cm}cm",
        f"%%pageheight {page_height_cm}cm",
        f"%%scale {scale}",
        "%%staffsep 1.2cm",
        "%%sysstaffsep 0.5cm",
        f'%%footer "{footer}"' if footer else '%%footer ""',
        '%%header ""',
    ]

    out: list[str] = []
    inserted = False
    for line in kept:
        out.append(line)
        if not inserted and line.lstrip().startswith("K:"):
            out.extend(layout)
            inserted = True

    return "\n".join(out).rstrip() + "\n"


def _clean_music_line(line: str) -> str:
    """Remove ABC elements that would confuse a simple note scan."""
    line = re.sub(r"^\[V:[^\]]*\]", "", line)
    line = re.sub(r"%[^\n]*", "", line)
    line = re.sub(r"![^!]*!", "", line)
    line = re.sub(r'"[^"]*"', "", line)
    line = re.sub(r"\[[^\]]*\]", "", line)  # chords; not used for range on SATB
    line = re.sub(r"\{[^}]*\}", "", line)  # grace notes
    line = re.sub(r"[|:\[\]()<>\-]", " ", line)
    line = re.sub(r"\b[zxZX]\b", " ", line)
    return line


_NOTE_RE = re.compile(
    r"(?P<acc>[\^_=]*)(?P<letter>[A-Ga-g])(?P<oct>[,']*)(?P<length>\d*(?:/\d*)?)?"
)
_PITCH = {"C": 0, "D": 2, "E": 4, "F": 5, "G": 7, "A": 9, "B": 11}


def notes_in_voice(text: str, voice: str | None = None) -> list[int]:
    """Return MIDI note numbers for a voice, ignoring key-signature accidentals.

    This is deliberately approximate: it is used to choose a comfortable
    transposition octave, not for harmonic analysis.
    """
    voice = voice or first_voice_name(text)
    if not voice:
        return []

    notes: list[int] = []
    for raw_line in music_lines_for_voice(text, voice):
        line = _clean_music_line(raw_line)
        for match in _NOTE_RE.finditer(line):
            letter = match.group("letter")
            octave = 5 if letter.islower() else 4
            octave += match.group("oct").count("'") - match.group("oct").count(",")
            accidental = match.group("acc")
            if "=" in accidental:
                offset = 0
            else:
                offset = accidental.count("^") - accidental.count("_")
            notes.append(12 * (octave + 1) + _PITCH[letter.upper()] + offset)
    return notes


def notes_by_voice(text: str) -> dict[str, list[int]]:
    """Return note lists for every declared voice, in source order."""
    result: dict[str, list[int]] = {}
    for voice in voice_names(text):
        notes = notes_in_voice(text, voice)
        if notes:
            result[voice] = notes
    return result


def range_summary(text: str, voice: str | None = None) -> dict[str, int | None]:
    notes = notes_in_voice(text, voice)
    if not notes:
        return {"count": 0, "min": None, "max": None, "median": None}
    return {
        "count": len(notes),
        "min": min(notes),
        "max": max(notes),
        "median": int(statistics.median(notes)),
    }
