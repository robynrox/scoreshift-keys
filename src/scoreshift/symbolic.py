"""Build a compact, original-key symbolic corpus for the client/PWA app.

Each piece is stored once, in its original key, as MusicXML and MIDI.  The
manifest records the signed semitone shift from that original key to each of
the twelve major keys, so the client can transpose and render without a second
server-side transposition.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import xml.etree.ElementTree as ET
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

from .abc import notes_by_voice, notes_in_voice, read_text
from .catalog import Piece, scan
from .keys import CIRCLE_OF_FIFTHS
from .lilypond import (
    abc_to_musicxml,
    clean_abc_for_conversion,
    dedupe_right_barlines,
    mark_pickup_measures,
)
from .pilot import slugify
from .render import render_midi
from .transpose import choose_shift
from .util import ensure_dir, file_info


def normalise_barlines(xml_path: Path) -> None:
    """Make the final barline thin-thick and section ends double-thin.

    abc2xml can emit ``light-heavy`` at an intermediate section end and
    ``light-light`` at the final bar.  The client renders the XML as written, so
    correct that here rather than relying on a renderer post-processor.
    """
    tree = ET.parse(xml_path)
    root = tree.getroot()
    for part in root.findall("part"):
        measures = part.findall("measure")
        if not measures:
            continue
        last = measures[-1]
        for measure in measures:
            for barline in measure.findall("barline"):
                if barline.get("location", "right") != "right":
                    continue
                if barline.find("repeat") is not None or barline.find("ending") is not None:
                    continue
                style = barline.find("bar-style")
                if measure is last:
                    if style is None:
                        style = ET.SubElement(barline, "bar-style")
                    style.text = "light-heavy"
                elif style is not None and style.text in ("light-heavy", "light-light"):
                    style.text = "light-light"
        if not last.findall("barline"):
            barline = ET.SubElement(last, "barline")
            barline.set("location", "right")
            ET.SubElement(barline, "bar-style").text = "light-heavy"
    tree.write(xml_path, encoding="unicode", xml_declaration=True)


_SECTION_WORD = re.compile(
    r"^(?:to\s+)?(?:refrain|verse|chorus)(?:\s+\d+)?$",
    re.IGNORECASE,
)


def strip_section_words(xml_path: Path) -> None:
    """Remove section labels such as Refrain and Verse, keeping the barlines."""
    tree = ET.parse(xml_path)
    root = tree.getroot()
    for parent in root.iter():
        for direction in list(parent.findall("direction")):
            for direction_type in list(direction.findall("direction-type")):
                for words in list(direction_type.findall("words")):
                    if _SECTION_WORD.match((words.text or "").strip()):
                        direction_type.remove(words)
                if not list(direction_type):
                    direction.remove(direction_type)
            if not list(direction):
                parent.remove(direction)
    tree.write(xml_path, encoding="unicode", xml_declaration=True)


def _symbolic_one(
    piece: Piece,
    source_dir: Path,
    out_dir: Path,
    work_root: Path,
) -> tuple[dict | None, list[str]]:
    stem = f"{piece.id}-{slugify(piece.title)}"
    pieces_dir = ensure_dir(out_dir / "pieces")
    work_dir = ensure_dir(work_root / stem)
    try:
        source_path = source_dir / piece.filename
        source_text = read_text(source_path)
        notes = notes_in_voice(source_text)
        voices = notes_by_voice(source_text)

        conversion_text = clean_abc_for_conversion(source_text)
        # ABC tooling is Latin-1 oriented; keep music and directives, replace
        # any stray punctuation in comments.
        conversion_text = conversion_text.encode(
            "latin-1", errors="replace"
        ).decode("latin-1")
        conversion_abc = work_dir / f"{stem}.abc"
        conversion_abc.write_text(conversion_text, encoding="latin-1")
        xml_path, _abc_result, abc_warnings = abc_to_musicxml(
            conversion_abc, work_dir / "xml"
        )
        dedupe_right_barlines(xml_path)
        mark_pickup_measures(xml_path)
        normalise_barlines(xml_path)
        strip_section_words(xml_path)

        final_xml = pieces_dir / f"{stem}.xml"
        shutil.copy2(xml_path, final_xml)
        midi_path, _midi_result, midi_warnings = render_midi(
            conversion_abc, pieces_dir, stem
        )
        if midi_path is None:
            return None, ["abc2midi did not produce a MIDI file"]

        shifts = {}
        for key in CIRCLE_OF_FIFTHS:
            shift, _rationale = choose_shift(
                piece.original_key, notes, target_key=key, voices=voices
            )
            shifts[key] = shift

        xml_info = file_info(final_xml)
        midi_info = file_info(midi_path)
        entry = {
            "id": piece.id,
            "title": piece.title,
            "tune": piece.tune,
            "composer": piece.composer,
            "author": piece.author,
            "original_key": piece.original_key,
            "meter": piece.meter,
            "bars": piece.bars,
            "rhythm_level": piece.rhythm_level,
            "rhythm_label": piece.rhythm_label,
            "shortest_note_name": piece.shortest_note_name,
            "has_tuplets": piece.has_tuplets,
            "has_dotted": piece.has_dotted,
            "difficulty_score": piece.difficulty_score,
            "difficulty_band": piece.difficulty_band,
            "difficulty_band_label": piece.difficulty_band_label,
            "xml": str(final_xml.relative_to(out_dir)),
            "xml_sha256": xml_info["sha256"],
            "xml_size": xml_info["size"],
            "midi": str(midi_path.relative_to(out_dir)),
            "midi_sha256": midi_info["sha256"],
            "midi_size": midi_info["size"],
            "shifts": shifts,
        }
        if abc_warnings or midi_warnings:
            entry["warnings"] = abc_warnings + midi_warnings
        return entry, []
    except Exception as exc:  # noqa: BLE001 - one bad piece must not stop the corpus
        for path in (pieces_dir / f"{stem}.xml", pieces_dir / f"{stem}.mid"):
            path.unlink(missing_ok=True)
        return None, [f"{type(exc).__name__}: {exc}"]
    finally:
        shutil.rmtree(work_dir, ignore_errors=True)


def build_symbolic(
    source_dir: Path,
    build_dir: Path,
    *,
    jobs: int = 0,
) -> dict:
    from .library import _eligible_pieces

    pieces = scan(source_dir)
    eligible, skipped = _eligible_pieces(pieces)
    out_dir = build_dir / "symbolic"
    if out_dir.exists():
        for name in ("pieces", "work", "corpus.json", "known-issues.json"):
            path = out_dir / name
            if path.is_dir():
                shutil.rmtree(path)
            elif path.exists():
                path.unlink()
    out_dir = ensure_dir(out_dir)
    work_root = ensure_dir(out_dir / "work")
    workers = jobs if jobs > 0 else min(8, os.cpu_count() or 1)

    results: dict[str, dict] = {}
    failures: list[dict] = []
    processed: Counter = Counter()

    def task(piece: Piece):
        return _symbolic_one(piece, source_dir, out_dir, work_root)

    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures = {pool.submit(task, piece): piece for piece in eligible}
        for future in as_completed(futures):
            piece = futures[future]
            entry, reasons = future.result()
            if entry is None:
                failures.append(
                    {
                        "id": piece.id,
                        "title": piece.title,
                        "reasons": reasons,
                    }
                )
            else:
                results[piece.id] = entry
            processed["done"] += 1
            if processed["done"] % 25 == 0:
                print(
                    f"  symbolic: {processed['done']}/{len(eligible)}",
                    flush=True,
                )

    entries = [results[piece.id] for piece in eligible if piece.id in results]
    manifest = {
        "schema": 1,
        "title": "ScoreShift Keys symbolic corpus",
        "description": (
            "Original-key SATB MusicXML and MIDI with signed shifts to the "
            "twelve major keys."
        ),
        "source": "Open Hymnal Project, edition 2026.11",
        "license": {
            "practice_files": "CC0-1.0",
            "compilation": "CC-BY-SA-4.0",
            "source_music": "Public Domain",
        },
        "reference_key": "original",
        "circle_of_fifths": list(CIRCLE_OF_FIFTHS),
        "piece_count": len(entries),
        "eligible_source_count": len(eligible),
        "pieces": entries,
    }
    (out_dir / "corpus.json").write_text(
        json.dumps(manifest, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    (out_dir / "known-issues.json").write_text(
        json.dumps(
            {
                "note": "Pieces omitted from the symbolic corpus during conversion.",
                "skipped_source": skipped,
                "failures": failures,
            },
            indent=2,
            sort_keys=True,
        )
        + "\n",
        encoding="utf-8",
    )
    shutil.rmtree(work_root, ignore_errors=True)
    print(
        f"Symbolic corpus: {len(entries)} pieces, "
        f"{sum(e['xml_size'] + e['midi_size'] for e in entries) / 1e6:.1f} MB "
        f"in {out_dir}",
        flush=True,
    )
    if failures:
        print(f"  Failures: {len(failures)} (see known-issues.json)", flush=True)
    return manifest
