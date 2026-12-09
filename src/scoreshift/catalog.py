"""Parse the Open Hymnal ABC corpus into a catalogue."""

from __future__ import annotations

import re
import sys
from dataclasses import asdict, dataclass, field
from pathlib import Path

from .abc import first_voice_name, music_lines_for_voice, normalise_key, read_text
from .rhythm import profile as rhythm_profile
from .scoring import score as difficulty_score

_STANDARD_SATB = ["S1V1", "S1V2", "S2V1", "S2V2"]


@dataclass
class Piece:
    id: str
    filename: str
    title: str
    aliases: list[str] = field(default_factory=list)
    tune: str = ""
    composer: str = ""
    author: str = ""
    meter: str = ""
    original_key: str = ""
    complexity: int | None = None
    category: str = ""
    voices: list[str] = field(default_factory=list)
    voice_count: int = 0
    layout: str = "unknown"
    bars: int = 0
    tempo: str = ""
    has_lyrics: bool = False
    shortest_note: float | None = None
    shortest_note_name: str = ""
    rhythm_level: int = 0
    rhythm_label: str = ""
    has_tuplets: bool = False
    has_dotted: bool = False
    accidental_count: int = 0
    accidental_points: int = 0
    dynamic_points: int = 0
    ornament_points: int = 0
    rhythm_points: int = 0
    difficulty_score: int = 0
    difficulty_band: int = 0
    difficulty_band_label: str = ""
    key_warnings: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return asdict(self)


def _first(pattern: str, text: str, default: str = "") -> str:
    match = re.search(pattern, text, re.M)
    return match.group(1).strip() if match else default


def _clean_tune(stem: str) -> str:
    if "-" not in stem:
        return stem.replace("_", " ")
    return stem.split("-", 1)[1].replace("_", " ")


def parse_piece(path: Path) -> Piece:
    match = re.match(r"^(\d+)\.(.*)\.abc$", path.name)
    if not match:
        raise ValueError(f"unexpected ABC filename: {path.name}")

    piece_id = match.group(1)
    stem = match.group(2)
    text = read_text(path)

    titles = [line.strip() for line in re.findall(r"^T:\s*(.*)$", text, re.M)]
    title = titles[0] if titles else stem.replace("_", " ")
    aliases = [line for line in titles[1:] if line]

    composer = _first(r"^%OHCOMPOSER\s+(.*)$", text)
    if not composer:
        composer = _first(r"^C:\s*Music:\s*(.*)$", text)

    author = _first(r"^%OHAUTHOR\s+(.*)$", text)
    if not author:
        author = _first(r"^C:\s*Words:\s*(.*)$", text)

    key_warnings: list[str] = []
    key_line = _first(r"^K:\s*(.*)$", text)
    key = key_line.split("%", 1)[0].strip().split()[0] if key_line else ""
    key = normalise_key(key)
    if key == "FC":
        key = "F"
        key_warnings.append("K:FC interpreted as F major")
    elif not key:
        key_warnings.append("no K: field found")

    voices = [v.strip() for v in re.findall(r"^V:\s*(\S+)", text, re.M)]
    if voices == _STANDARD_SATB:
        layout = "satb"
    elif len(voices) == 2:
        layout = "two-voice"
    elif voices:
        layout = "custom"
    else:
        layout = "unknown"

    first_voice = first_voice_name(text)
    bars = 0
    if first_voice:
        bars = sum(line.count("|") for line in music_lines_for_voice(text, first_voice))

    complexity_text = _first(r"^%OHCOMPLEXITY\s+(\d+)", text)
    complexity = int(complexity_text) if complexity_text else None

    tempo = _first(r"\[Q:([^\]]+)\]", text)
    rhythm = rhythm_profile(text)
    score = difficulty_score(text, rhythm)

    return Piece(
        id=piece_id,
        filename=path.name,
        title=title,
        aliases=aliases,
        tune=_clean_tune(stem),
        composer=composer,
        author=author,
        meter=_first(r"^M:\s*(\S+)", text),
        original_key=key,
        complexity=complexity,
        category=_first(r"^%OHCATEGORY\s+(.*)$", text),
        voices=voices,
        voice_count=len(voices),
        layout=layout,
        bars=bars,
        tempo=tempo,
        has_lyrics=bool(re.search(r"^w:", text, re.M)),
        shortest_note=rhythm.shortest_note,
        shortest_note_name=rhythm.shortest_note_name,
        rhythm_level=rhythm.level,
        rhythm_label=rhythm.label,
        has_tuplets=rhythm.has_tuplets,
        has_dotted=rhythm.has_dotted,
        accidental_count=score.accidental_count,
        accidental_points=score.accidental_points,
        dynamic_points=score.dynamic_points,
        ornament_points=score.ornament_points,
        rhythm_points=score.rhythm_points,
        difficulty_score=score.total,
        difficulty_band=score.band,
        difficulty_band_label=score.band_label,
        key_warnings=key_warnings,
    )


def scan(source_dir: Path) -> list[Piece]:
    pieces: list[Piece] = []
    for path in sorted(source_dir.glob("*.abc")):
        try:
            pieces.append(parse_piece(path))
        except Exception as exc:  # noqa: BLE001 - keep the catalogue usable
            print(f"warning: could not parse {path.name}: {exc}", file=sys.stderr)
    return pieces


def summary(pieces: list[Piece]) -> dict:
    from collections import Counter

    return {
        "count": len(pieces),
        "keys": dict(Counter(p.original_key for p in pieces).most_common()),
        "complexity": dict(
            sorted(Counter(p.complexity for p in pieces).items(), key=lambda kv: (kv[0] is None, kv[0]))
        ),
        "layouts": dict(Counter(p.layout for p in pieces).most_common()),
        "rhythms": dict(
            sorted(Counter(p.rhythm_level for p in pieces).items())
        ),
        "difficulty_bands": dict(
            sorted(Counter(p.difficulty_band for p in pieces).items())
        ),
        "with_lyrics": sum(1 for p in pieces if p.has_lyrics),
    }
