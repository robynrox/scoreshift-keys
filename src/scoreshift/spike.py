"""Run a one-piece transposition and rendering spike."""

from __future__ import annotations

import json
from pathlib import Path

from . import buildinfo, config
from .abc import notes_by_voice, notes_in_voice, range_summary, read_text, strip_for_score
from .catalog import Piece, scan
from .lilypond import clean_abc_for_conversion
from .render import pdf_to_png, render_piece
from .transpose import choose_shift, transpose_abc
from .util import file_info

_NOTE_NAMES = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]


def midi_name(note: int | None) -> str:
    if note is None:
        return "?"
    return f"{_NOTE_NAMES[note % 12]}{note // 12 - 1}"


def _range_text(summary: dict) -> str:
    if not summary["count"]:
        return "no notes detected"
    return f"{midi_name(summary['min'])}-{midi_name(summary['max'])}"


def _relative(path: Path, base: Path) -> str:
    try:
        return str(path.relative_to(base))
    except ValueError:
        return str(path)


def find_piece(source_dir: Path, piece_id: str) -> Piece:
    pieces = scan(source_dir)
    for piece in pieces:
        if piece.id == piece_id:
            return piece
    raise SystemExit(f"piece {piece_id!r} not found in {source_dir}")


def run_spike(
    source_dir: Path,
    build_dir: Path,
    piece_id: str = "027",
    *,
    target_key: str = "C",
    scale: float = config.SCORE_SCALE,
    override_shift: int | None = None,
    bar_numbers: bool = True,
) -> dict:
    piece = find_piece(source_dir, piece_id)
    source_path = source_dir / piece.filename
    out_dir = build_dir / "spike" / piece.id
    out_dir.mkdir(parents=True, exist_ok=True)

    original_text = read_text(source_path)
    original_range = range_summary(original_text)
    original_notes = notes_in_voice(original_text)
    original_voices = notes_by_voice(original_text)

    if override_shift is None:
        shift, rationale = choose_shift(
            piece.original_key, original_notes, target_key=target_key, voices=original_voices
        )
    else:
        shift, rationale = override_shift, f"override: {override_shift:+d} semitones"

    level = piece.rhythm_level or "?"
    original_footer = f"OH {piece.id} | Level {level} | {piece.original_key} major"
    transposed_footer = f"OH {piece.id} | Level {level} | {target_key} major"

    original_score_path = out_dir / f"{piece.id}-original-score.abc"
    original_score_path.write_text(
        strip_for_score(original_text, scale=scale, footer=original_footer),
        encoding="utf-8",
    )
    original_render_path = out_dir / f"{piece.id}-original-render.abc"
    original_render_path.write_text(
        clean_abc_for_conversion(original_text),
        encoding="latin-1",
    )

    raw_transposed_path = out_dir / f"{piece.id}-transposed.abc"
    transpose_result = transpose_abc(source_path, raw_transposed_path, shift)
    transposed_text = read_text(raw_transposed_path)
    transposed_range = range_summary(transposed_text)
    transposed_score_path = out_dir / f"{piece.id}-{target_key.lower()}-major-score.abc"
    transposed_score_path.write_text(
        strip_for_score(transposed_text, scale=scale, footer=transposed_footer),
        encoding="utf-8",
    )
    transposed_render_path = out_dir / f"{piece.id}-{target_key.lower()}-major-render.abc"
    transposed_render_path.write_text(
        clean_abc_for_conversion(transposed_text),
        encoding="latin-1",
    )

    original_render = render_piece(
        original_render_path,
        out_dir,
        f"{piece.id}-original",
        renderer="lilypond",
        bars=piece.bars,
        key=piece.original_key,
        meter=piece.meter,
        footer=original_footer,
        staff_size=config.SCORE_STAFF_SIZE,
        bar_numbers=bar_numbers,
    )
    transposed_render = render_piece(
        transposed_render_path,
        out_dir,
        f"{piece.id}-{target_key.lower()}-major",
        renderer="lilypond",
        bars=piece.bars,
        key=target_key,
        meter=piece.meter,
        footer=transposed_footer,
        staff_size=config.SCORE_STAFF_SIZE,
        bar_numbers=bar_numbers,
    )

    original_png = pdf_to_png(original_render.pdf, out_dir, f"{piece.id}-original")
    transposed_png = pdf_to_png(
        transposed_render.pdf, out_dir, f"{piece.id}-{target_key.lower()}-major"
    )

    pdf_warnings = original_render.pdf_warnings + transposed_render.pdf_warnings
    midi_warnings = original_render.midi_warnings + transposed_render.midi_warnings
    if transpose_result.returncode != 0:
        message = (
            f"abc2abc exited {transpose_result.returncode}: "
            f"{transpose_result.stderr.strip()}"
        )
        pdf_warnings.append(message)
    warnings = pdf_warnings + midi_warnings

    report = {
        "piece": piece.to_dict(),
        "target_key": target_key,
        "shift": shift,
        "rationale": rationale,
        "ranges": {
            "original": original_range,
            "transposed": transposed_range,
        },
        "transposition_command": transpose_result.as_dict(),
        "outputs": {
            "original_score_abc": _relative(original_score_path, build_dir),
            "original_render_abc": _relative(original_render_path, build_dir),
            "transposed_abc": _relative(raw_transposed_path, build_dir),
            "transposed_score_abc": _relative(transposed_score_path, build_dir),
            "transposed_render_abc": _relative(transposed_render_path, build_dir),
            "original_pdf": file_info(original_render.pdf),
            "original_midi": original_render.midi_info,
            "original_png": _relative(original_png, build_dir) if original_png else None,
            "transposed_pdf": file_info(transposed_render.pdf),
            "transposed_midi": transposed_render.midi_info,
            "transposed_png": _relative(transposed_png, build_dir) if transposed_png else None,
        },
        "page_counts": {
            "original": original_render.page_count,
            "transposed": transposed_render.page_count,
        },
        "commands": original_render.commands + transposed_render.commands,
        "warnings": warnings,
        "pdf_warnings": pdf_warnings,
        "midi_warnings": midi_warnings,
    }

    report_path = out_dir / "spike-report.json"
    report_path.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")

    info = buildinfo.collect(
        source_dir,
        extra={
            "command": "spike",
            "piece_id": piece.id,
            "target_key": target_key,
            "shift": shift,
        },
    )
    buildinfo.write(build_dir, info)

    print(f"Spike: {piece.id} {piece.title}")
    print(f"  original key: {piece.original_key}; target: {target_key}; shift: {shift:+d}")
    print(f"  {rationale}")
    print(
        f"  soprano range: {_range_text(original_range)} -> "
        f"{_range_text(transposed_range)} (approximate)"
    )
    print(f"  PDF: {_relative(transposed_render.pdf, Path.cwd())} "
          f"({transposed_render.page_count} page(s))")
    if transposed_render.midi:
        print(f"  MIDI: {_relative(transposed_render.midi, Path.cwd())}")
    if transposed_png:
        print(f"  preview: {_relative(transposed_png, Path.cwd())}")
    print(f"  report: {_relative(report_path, Path.cwd())}")
    if pdf_warnings:
        print(f"  score warnings: {len(pdf_warnings)} (see spike-report.json)")
    if midi_warnings:
        print(f"  MIDI warnings: {len(midi_warnings)} (score unaffected)")

    return report
