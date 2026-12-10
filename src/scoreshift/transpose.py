"""Key handling and ABC transposition."""

from __future__ import annotations

import statistics
from pathlib import Path

from .abc import normalise_key, read_text
from .process import CommandResult, run_bytes

KEY_TO_PC = {
    "C": 0,
    "G": 7,
    "D": 2,
    "A": 9,
    "E": 4,
    "B": 11,
    "F": 5,
    "Bb": 10,
    "Eb": 3,
    "Ab": 8,
    "Db": 1,
    "F#": 6,
    "FC": 5,  # one malformed source file
}

# Comfortable range for the soprano line when choosing an octave displacement.
SOPRANO_LOW = 60  # C4
SOPRANO_HIGH = 84  # C6
SOPRANO_TARGET_MEDIAN = 72  # C5

# Comfortable written ranges, highest voice first.  These keep the inner voices
# on the keyboard staves rather than choosing an octave that only suits the
# soprano line.
VOICE_RANGES = (
    (60, 79),  # soprano: C4-G5
    (55, 72),  # alto: G3-C5
    (48, 64),  # tenor: C3-E4
    (40, 60),  # bass: E2-C4
)


def key_pitch_class(key: str) -> int:
    if key not in KEY_TO_PC:
        raise ValueError(f"unsupported key: {key!r}")
    return KEY_TO_PC[key]


def _cost(shift: int, notes: list[int]) -> float:
    shifted = [note + shift for note in notes]
    median = statistics.median(shifted)
    outside = max(0, SOPRANO_LOW - min(shifted)) + max(0, max(shifted) - SOPRANO_HIGH)
    return (
        abs(median - SOPRANO_TARGET_MEDIAN)
        + outside * 2.0
        + abs(shift) * 0.02
    )


def _voice_cost(shift: int, voices: dict[str, list[int]]) -> float:
    ordered = sorted(voices.values(), key=statistics.median, reverse=True)
    penalty = 0.0
    for notes, (low, high) in zip(ordered, VOICE_RANGES):
        shifted = [note + shift for note in notes]
        penalty += max(0, low - min(shifted)) + max(0, max(shifted) - high)
    return penalty * 2.0 + abs(shift) * 0.02


def choose_shift(
    original_key: str,
    notes: list[int] | None = None,
    *,
    target_key: str = "C",
    voices: dict[str, list[int]] | None = None,
) -> tuple[int, str]:
    """Choose a semitone shift to the target key.

    The shift is chosen by pitch class, then the octave is chosen to keep the
    soprano line in a comfortable range. Returns (shift, rationale).
    """
    notes = notes or []
    tonic = key_pitch_class(original_key)
    target = key_pitch_class(target_key)
    base = (target - tonic) % 12
    candidates = sorted({base, base - 12, base + 12})

    usable_voices = {
        voice: values for voice, values in (voices or {}).items() if values
    }
    if usable_voices:
        scored = [(_voice_cost(shift, usable_voices), shift) for shift in candidates]
        scored.sort(key=lambda item: (item[0], abs(item[1]), item[1] > 0))
        best_cost, best_shift = scored[0]
        return best_shift, (
            f"{original_key}->{target_key}: base shift {base:+d}; "
            f"chose {best_shift:+d} by SATB-range cost {best_cost:.2f}"
        )
    if notes:
        scored = [(_cost(shift, notes), shift) for shift in candidates]
        scored.sort(key=lambda item: (item[0], abs(item[1]), item[1] > 0))
        best_cost, best_shift = scored[0]
        return best_shift, (
            f"{original_key}->{target_key}: base shift {base:+d}; "
            f"chose {best_shift:+d} by soprano-range cost {best_cost:.2f}"
        )

    best_shift = min(candidates, key=lambda shift: (abs(shift), shift > 0))
    return best_shift, f"{original_key}->{target_key}: no notes; chose nearest shift {best_shift:+d}"


def transpose_abc(
    src: Path,
    dst: Path,
    semitones: int,
    *,
    expected_key: str = "C",
) -> CommandResult:
    """Transpose an ABC file with abc2abc, which writes to stdout."""
    result = run_bytes(["abc2abc", str(src), "-t", str(semitones)], check=False)
    if not result.stdout:
        raise RuntimeError(
            f"abc2abc produced no output for {src}; stderr:\n{result.stderr}"
        )
    dst.write_text(result.stdout, encoding="latin-1")

    key = first_key(dst)
    expected = normalise_key(expected_key)
    if key != expected:
        raise RuntimeError(
            f"expected transposed key {expected}, got {key!r} in {dst}; "
            f"abc2abc stderr:\n{result.stderr}"
        )
    return result


def first_key(path: Path) -> str:
    for line in read_text(path).splitlines():
        if line.startswith("K:"):
            value = line[2:].split("%", 1)[0].strip()
            if value:
                return normalise_key(value.split()[0])
    return ""
