"""Build the multi-key score library used by the practice app.

The library contains every eligible standard SATB piece, grouped by rhythmic
difficulty: shortest note value, with tuplets as the top level.
"""

from __future__ import annotations

import csv
import json
import os
import re
import shutil
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from urllib.parse import quote

from . import buildinfo
from .abc import notes_by_voice, notes_in_voice, read_text
from .catalog import Piece, scan
from .keys import CIRCLE_OF_FIFTHS, KEY_SLUGS, key_slug
from .lilypond import clean_abc_for_conversion, measure_duration_issues
from .pilot import slugify
from .process import run
from .render import render_midi, render_piece
from .transpose import choose_shift, transpose_abc
from .util import ensure_dir, file_info


def _web_dir() -> Path:
    env = os.environ.get("SCORESHIFT_WEB")
    if env:
        return Path(env)
    return Path(__file__).resolve().parents[2] / "web"


def _copy_app(library_dir: Path) -> None:
    web = _web_dir()
    if not web.is_dir():
        raise FileNotFoundError(f"web app source not found at {web}")
    for name in ("index.html", "style.css", "app.js", "credits.html"):
        source = web / name
        if source.exists():
            shutil.copy2(source, library_dir / name)
    licenses = web / "licenses"
    if licenses.is_dir():
        shutil.copytree(licenses, library_dir / "licenses", dirs_exist_ok=True)
    for name in ("LICENSE", "LICENSE-CC0", "LICENSE-CC-BY-SA"):
        license_file = web.parent / name
        if license_file.exists():
            shutil.copy2(license_file, library_dir / name)
    vendor = web / "vendor"
    if vendor.is_dir():
        shutil.copytree(vendor, library_dir / "vendor", dirs_exist_ok=True)


def _ordered_keys(keys: list[str] | None) -> list[str]:
    if not keys:
        return list(CIRCLE_OF_FIFTHS)
    unknown = [key for key in keys if key not in KEY_SLUGS]
    if unknown:
        raise SystemExit(f"unknown key(s): {', '.join(unknown)}")
    wanted = set(keys)
    return [key for key in CIRCLE_OF_FIFTHS if key in wanted]


def _eligible_pieces(pieces: list[Piece]) -> tuple[list[Piece], dict]:
    eligible: list[Piece] = []
    skipped = Counter()
    for piece in pieces:
        if piece.layout != "satb":
            skipped[f"layout {piece.layout}"] += 1
            continue
        if piece.meter in ("none", "") or not re.fullmatch(r"\d+/\d+", piece.meter):
            skipped["no time signature"] += 1
            continue
        if piece.key_warnings:
            skipped["source key warning"] += 1
            continue
        eligible.append(piece)
    return eligible, dict(skipped)


def _pdf_page_count(path: Path) -> int | None:
    try:
        result = run(["qpdf", "--show-npages", str(path)], check=False)
        if result.returncode == 0:
            return int(result.stdout.strip())
    except Exception:  # noqa: BLE001 - reuse is best-effort
        pass
    return None


def _source_pdf_url(piece: Piece) -> str:
    stem = piece.filename.rsplit(".", 1)[0]
    if len(stem) >= 4 and stem[:3].isdigit() and stem[3] == ".":
        stem = stem[4:]
    return f"https://openhymnal.org/Pdf/{quote(stem)}.pdf"


def _entry(
    piece: Piece,
    key: str,
    shift: int,
    rationale: str,
    level: int,
    staff_size: int | None,
    page_count: int | None,
    pdf_path: Path,
    midi_path: Path,
    pdf_info: dict,
    midi_info: dict | None,
    pdf_warnings: list[str],
    midi_warnings: list[str],
    library_dir: Path,
) -> dict:
    return {
        "id": piece.id,
        "title": piece.title,
        "tune": piece.tune,
        "composer": piece.composer,
        "author": piece.author,
        "original_key": piece.original_key,
        "target_key": key,
        "meter": piece.meter,
        "bars": piece.bars,
        "shift": shift,
        "rationale": rationale,
        "rhythm_level": level,
        "rhythm_label": piece.rhythm_label,
        "shortest_note": piece.shortest_note,
        "shortest_note_name": piece.shortest_note_name,
        "has_tuplets": piece.has_tuplets,
        "has_dotted": piece.has_dotted,
        "accidental_count": piece.accidental_count,
        "accidental_points": piece.accidental_points,
        "dynamic_points": piece.dynamic_points,
        "ornament_points": piece.ornament_points,
        "rhythm_points": piece.rhythm_points,
        "difficulty_score": piece.difficulty_score,
        "difficulty_band": piece.difficulty_band,
        "difficulty_band_label": piece.difficulty_band_label,
        "catalogue_complexity": piece.complexity,
        "staff_size": staff_size,
        "page_count": page_count,
        "pdf": str(pdf_path.relative_to(library_dir)),
        "source_pdf": _source_pdf_url(piece),
        "midi": str(midi_path.relative_to(library_dir)) if midi_info else None,
        "pdf_sha256": pdf_info["sha256"],
        "pdf_size": pdf_info["size"],
        "midi_sha256": midi_info["sha256"] if midi_info else None,
        "midi_size": midi_info["size"] if midi_info else None,
        "pdf_warnings": pdf_warnings,
        "midi_warnings": midi_warnings,
    }


def _render_one(
    piece: Piece,
    key: str,
    source_dir: Path,
    library_dir: Path,
    work_root: Path,
    *,
    staff_sizes: tuple[int, ...] = (19, 18, 17, 16, 15, 14),
    reuse_existing: bool = False,
) -> tuple[dict | None, list[str]]:
    stem = f"{piece.id}-{slugify(piece.title)}"
    level = piece.rhythm_level
    rhythm_dir = ensure_dir(
        library_dir / "keys" / key_slug(key) / f"rhythm-{level}"
    )
    work_dir = ensure_dir(work_root / key_slug(key) / stem)
    reasons: list[str] = []

    try:
        source_path = source_dir / piece.filename
        source_text = read_text(source_path)
        notes = notes_in_voice(source_text)
        voices = notes_by_voice(source_text)
        shift, rationale = choose_shift(
            piece.original_key, notes, target_key=key, voices=voices
        )

        raw_transposed = work_dir / f"{stem}-transposed.abc"
        transpose_abc(source_path, raw_transposed, shift, expected_key=key)
        transposed_text = read_text(raw_transposed)
        render_abc = work_dir / f"{stem}-render.abc"
        render_abc.write_text(
            clean_abc_for_conversion(transposed_text),
            encoding="latin-1",
        )

        pdf_path = rhythm_dir / f"{stem}.pdf"
        midi_path = rhythm_dir / f"{stem}.mid"

        if reuse_existing and pdf_path.exists():
            page_count = _pdf_page_count(pdf_path)
            if page_count:
                midi_warnings: list[str] = []
                if not midi_path.exists():
                    _midi, _commands, midi_warnings = render_midi(
                        render_abc, rhythm_dir, stem
                    )
                pdf_info = file_info(pdf_path)
                midi_info = file_info(midi_path) if midi_path.exists() else None
                entry = _entry(
                    piece,
                    key,
                    shift,
                    rationale,
                    level,
                    None,
                    page_count,
                    pdf_path,
                    midi_path,
                    pdf_info,
                    midi_info,
                    [],
                    midi_warnings,
                    library_dir,
                )
                shutil.rmtree(work_dir, ignore_errors=True)
                return entry, []
            pdf_path.unlink(missing_ok=True)

        footer = f"OH {piece.id} | Level {level} | {key} major"
        result = None
        staff_size = staff_sizes[0]
        for staff_size in staff_sizes:
            result = render_piece(
                render_abc,
                rhythm_dir,
                stem,
                renderer="lilypond",
                bars=piece.bars,
                key=key,
                meter=piece.meter,
                footer=footer,
                staff_size=staff_size,
                work_dir=work_dir,
                bar_numbers=True,
            )
            if result.page_count == 1 and not result.pdf_warnings:
                break

        assert result is not None

        xml_files = sorted((work_dir / "xml").glob("*.xml"))
        duration_issues = measure_duration_issues(xml_files[0]) if xml_files else []
        if not xml_files:
            reasons.append("no MusicXML produced")
        else:
            for issue in duration_issues[:4]:
                reasons.append(
                    f"measure {issue['measure']} ({issue['part']}) has "
                    f"{issue['actual']} duration units, expected {issue['expected']}"
                )
            if len(duration_issues) > 4:
                reasons.append(f"... and {len(duration_issues) - 4} more duration issues")

        if reasons:
            pdf_path.unlink(missing_ok=True)
            midi_path.unlink(missing_ok=True)
            shutil.rmtree(work_dir, ignore_errors=True)
            return None, reasons

        pdf_info = file_info(pdf_path)
        midi_info = file_info(midi_path) if midi_path.exists() else None
        entry = _entry(
            piece,
            key,
            shift,
            rationale,
            level,
            staff_size,
            result.page_count,
            pdf_path,
            midi_path,
            pdf_info,
            midi_info,
            result.pdf_warnings,
            result.midi_warnings,
            library_dir,
        )
        shutil.rmtree(work_dir, ignore_errors=True)
        return entry, []
    except Exception as exc:  # noqa: BLE001 - one bad piece must not stop the library
        for path in (
            rhythm_dir / f"{stem}.pdf",
            rhythm_dir / f"{stem}.mid",
            *rhythm_dir.glob(f"{stem}-page-*.png"),
        ):
            path.unlink(missing_ok=True)
        shutil.rmtree(work_dir, ignore_errors=True)
        return None, [f"{type(exc).__name__}: {exc}"]


APP_FIELDS = (
    "id",
    "title",
    "tune",
    "original_key",
    "target_key",
    "meter",
    "bars",
    "rhythm_level",
    "rhythm_label",
    "shortest_note_name",
    "has_tuplets",
    "has_dotted",
    "difficulty_score",
    "difficulty_band",
    "difficulty_band_label",
    "page_count",
    "pdf",
    "source_pdf",
    "midi",
)


def _app_manifest(manifest: dict) -> dict:
    return {
        "schema": manifest.get("schema", 1),
        "title": manifest.get("title", "ScoreShift Keys"),
        "circle_of_fifths": manifest["circle_of_fifths"],
        "rhythms": manifest["rhythms"],
        "difficulty_bands": manifest.get("difficulty_bands", []),
        "piece_count": manifest["piece_count"],
        "keys": [
            {
                "label": key_entry["label"],
                "slug": key_entry["slug"],
                "pieces": [
                    {field: piece.get(field) for field in APP_FIELDS}
                    for piece in key_entry["pieces"]
                ],
            }
            for key_entry in manifest["keys"]
        ],
    }


def _write_manifest(library_dir: Path, manifest: dict) -> None:
    (library_dir / "manifest.json").write_text(
        json.dumps(manifest, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    (library_dir / "app.json").write_text(
        json.dumps(_app_manifest(manifest), separators=(",", ":")) + "\n",
        encoding="utf-8",
    )

    fields = [
        "target_key",
        "rhythm_level",
        "rhythm_label",
        "id",
        "title",
        "tune",
        "composer",
        "author",
        "original_key",
        "meter",
        "bars",
        "shift",
        "shortest_note",
        "shortest_note_name",
        "has_tuplets",
        "has_dotted",
        "accidental_count",
        "accidental_points",
        "dynamic_points",
        "ornament_points",
        "rhythm_points",
        "difficulty_score",
        "difficulty_band",
        "difficulty_band_label",
        "page_count",
        "pdf",
        "source_pdf",
        "midi",
        "pdf_sha256",
        "midi_sha256",
    ]
    with (library_dir / "manifest.csv").open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        for key_entry in manifest["keys"]:
            for piece in key_entry["pieces"]:
                writer.writerow({field: piece.get(field) for field in fields})


def _write_readme(library_dir: Path, manifest: dict) -> None:
    rhythm_text = "\n".join(
        f"- Level {entry['level']} — {entry['label']}: {entry['count']} piece(s)"
        for entry in manifest["rhythms"]
    )
    text = f"""# ScoreShift Keys

{manifest['piece_count']} scores across {len(manifest['keys'])} major keys.

Each score is a PDF, A4, full SATB, with no title or lyrics, bar numbers on
every full bar, and a small footer showing the source piece, rhythm level and
key. Short pieces fit one page; longer pieces span two pages and scroll in the
app. The app renders the PDFs directly; there are no duplicate page images.

The app's difficulty selector uses the shortest note value, with tuplets as
the top level:

{rhythm_text}

Each score also records an objective difficulty score: accidentals (ignoring
the key signature), dynamics, ornaments and note-length points. These are
shown in the app's Info panel.

## Practice app

From the project root:

```bash
make library   # build or refresh this library
make app       # serve it at http://<mac-ip>:8000/
```

Open the URL on the iPad (same Wi-Fi) or in any browser. The app shows a random
unseen piece from the selected key and difficulty. There is no timer and no
checker: look for as long as you like, play it once, then press “Next piece”.

The score PDFs are in `keys/<key>/rhythm-<level>/` if you prefer to print them
or send them to forScore.

## Known issues

Candidates excluded by the duration check or key-specific build failures are
listed in `known-issues.json` and in the project's `docs/known-issues.md`.

## Licence

The pipeline and web app code are GPL-3.0 (`LICENSE`). Individual generated
PDFs and MIDI files are dedicated to the public domain under CC0 1.0
(`LICENSE-CC0`). The compilation as a whole — selection, ordering, presentation
and manifests — is CC BY-SA 4.0 (`LICENSE-CC-BY-SA`); credit ScoreShift Keys and the
Open Hymnal Project when redistributing the collection as a body. The underlying
Open Hymnal music is public domain.
"""
    (library_dir / "README.md").write_text(text, encoding="utf-8")


def enrich_library(source_dir: Path, build_dir: Path) -> dict:
    """Add objective difficulty scores to an existing library without re-rendering."""
    library_dir = build_dir / "library"
    manifest_path = library_dir / "manifest.json"
    if not manifest_path.exists():
        raise SystemExit("No library manifest found. Run `make library` first.")

    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    pieces = {piece.id: piece for piece in scan(source_dir)}
    bands: Counter = Counter()

    for key_entry in manifest.get("keys", []):
        for entry in key_entry.get("pieces", []):
            piece = pieces.get(entry["id"])
            if piece is None:
                continue
            for old_field in (
                "png",
                "pngs",
                "png_sha256",
                "png_sha256s",
                "png_size",
                "png_sizes",
            ):
                entry.pop(old_field, None)
            entry.update(
                {
                    "accidental_count": piece.accidental_count,
                    "accidental_points": piece.accidental_points,
                    "dynamic_points": piece.dynamic_points,
                    "ornament_points": piece.ornament_points,
                    "rhythm_points": piece.rhythm_points,
                    "difficulty_score": piece.difficulty_score,
                    "difficulty_band": piece.difficulty_band,
                    "difficulty_band_label": piece.difficulty_band_label,
                    "source_pdf": _source_pdf_url(piece),
                }
            )
            bands[(piece.difficulty_band, piece.difficulty_band_label)] += 1

    manifest["title"] = "ScoreShift Keys"
    manifest["difficulty_bands"] = [
        {"band": band, "label": label, "count": count}
        for (band, label), count in sorted(bands.items())
    ]
    _write_manifest(library_dir, manifest)
    _write_readme(library_dir, manifest)
    _copy_app(library_dir)
    print(f"Enriched {manifest.get('piece_count', 0)} library entries with difficulty scores.")
    return manifest


def _render_task(
    piece: Piece,
    key: str,
    source_dir: Path,
    library_dir: Path,
    work_root: Path,
    reuse_existing: bool,
) -> tuple[dict | None, list[str]]:
    try:
        return _render_one(
            piece,
            key,
            source_dir,
            library_dir,
            work_root,
            reuse_existing=reuse_existing,
        )
    except Exception as exc:  # noqa: BLE001 - one bad piece must not stop the library
        return None, [f"{type(exc).__name__}: {exc}"]


def build_library(
    source_dir: Path,
    build_dir: Path,
    *,
    target_keys: list[str] | None = None,
    jobs: int = 0,
    resume: bool = False,
) -> dict:
    pieces = scan(source_dir)
    eligible, skipped = _eligible_pieces(pieces)
    keys = _ordered_keys(target_keys)
    workers = jobs if jobs > 0 else min(8, os.cpu_count() or 1)

    library_dir = build_dir / "library"
    if library_dir.exists():
        for name in (
            "keys",
            "work",
            "manifest.json",
            "manifest.csv",
            "known-issues.json",
            "build-info.json",
            "index.html",
            "style.css",
            "app.js",
            "README.md",
        ):
            if resume and name == "keys":
                continue
            path = library_dir / name
            if path.is_dir():
                shutil.rmtree(path)
            elif path.exists():
                path.unlink()

    library_dir = ensure_dir(library_dir)
    work_root = ensure_dir(library_dir / "work")
    if resume:
        for old_png in (library_dir / "keys").rglob("*-page-*.png"):
            old_png.unlink(missing_ok=True)
        print("Resuming: existing PDFs are reused where valid.", flush=True)
    _copy_app(library_dir)

    results: dict[tuple[str, str], tuple[dict | None, list[str]]] = {}
    processed: Counter = Counter()
    total = len(keys) * len(eligible)
    print(f"Rendering {total} scores with {workers} worker(s).", flush=True)

    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures = {
            pool.submit(
                _render_task,
                piece,
                key,
                source_dir,
                library_dir,
                work_root,
                resume,
            ): (key, piece)
            for key in keys
            for piece in eligible
        }
        for future in as_completed(futures):
            key, piece = futures[future]
            entry, reasons = future.result()
            results[(key, piece.id)] = (entry, reasons)
            processed[key] += 1
            if processed[key] % 25 == 0 or processed[key] == len(eligible):
                print(
                    f"  {key}: {processed[key]}/{len(eligible)} processed",
                    flush=True,
                )

    key_entries: list[dict] = []
    failures: list[dict] = []

    for key in keys:
        key_pieces: list[dict] = []
        for piece in eligible:
            entry, reasons = results[(key, piece.id)]
            if entry is None:
                failures.append(
                    {
                        "target_key": key,
                        "id": piece.id,
                        "title": piece.title,
                        "rhythm_level": piece.rhythm_level,
                        "reasons": reasons,
                    }
                )
                continue
            key_pieces.append(entry)
        key_entries.append(
            {"label": key, "slug": key_slug(key), "pieces": key_pieces}
        )
        print(f"  {key}: {len(key_pieces)}/{len(eligible)} scores", flush=True)

    all_pieces = [piece for key_entry in key_entries for piece in key_entry["pieces"]]
    rhythm_counts = Counter(
        (piece["rhythm_level"], piece["rhythm_label"]) for piece in all_pieces
    )
    rhythms = [
        {"level": level, "label": label, "count": count}
        for (level, label), count in sorted(rhythm_counts.items())
    ]
    band_counts = Counter(
        (piece["difficulty_band"], piece["difficulty_band_label"])
        for piece in all_pieces
    )
    difficulty_bands = [
        {"band": band, "label": label, "count": count}
        for (band, label), count in sorted(band_counts.items())
    ]
    manifest = {
        "schema": 1,
        "title": "ScoreShift Keys",
        "circle_of_fifths": [key_entry["label"] for key_entry in key_entries],
        "rhythms": rhythms,
        "difficulty_bands": difficulty_bands,
        "keys": key_entries,
        "piece_count": len(all_pieces),
        "eligible_piece_count": len(eligible),
    }
    _write_manifest(library_dir, manifest)
    _write_readme(library_dir, manifest)

    pilot_known: dict = {}
    pilot_issues_path = build_dir / "pilot" / "known-issues.json"
    if pilot_issues_path.exists():
        pilot_known = json.loads(pilot_issues_path.read_text(encoding="utf-8"))
    known = {
        "note": (
            "Candidates excluded by the duration check, key-specific build "
            "failures, or unsupported source layout. These may be source errors, "
            "converter issues, or format limitations."
        ),
        "excluded_candidates": pilot_known.get("pieces", []),
        "skipped_source_count": skipped,
        "build_failures": failures,
    }
    (library_dir / "known-issues.json").write_text(
        json.dumps(known, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )

    info = buildinfo.collect(
        source_dir,
        extra={
            "command": "library",
            "keys": keys,
            "piece_count": len(all_pieces),
            "eligible_piece_count": len(eligible),
            "failure_count": len(failures),
            "jobs": workers,
            "resume": resume,
        },
    )
    buildinfo.write(library_dir, info)

    print(f"Library: {len(all_pieces)} scores across {len(keys)} keys in {library_dir}")
    print(f"  Eligible source pieces: {len(eligible)}")
    print(f"  Manifest: {library_dir / 'manifest.json'}")
    print(f"  App: {library_dir / 'index.html'}")
    if failures:
        print(f"  Build failures: {len(failures)} (see known-issues.json)")
    print("  Serve with `make app`, then open http://<mac-ip>:8000/")
    return manifest
