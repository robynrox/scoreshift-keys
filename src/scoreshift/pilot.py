"""Build the 20-piece C-major sight-reading pilot."""

from __future__ import annotations

import csv
import html
import json
import re
import shutil
import unicodedata
from pathlib import Path

from . import buildinfo, config
from .abc import notes_by_voice, notes_in_voice, read_text
from .catalog import Piece, scan
from .lilypond import clean_abc_for_conversion, measure_duration_issues
from .render import render_piece
from .transpose import choose_shift, transpose_abc
from .util import ensure_dir, file_info

# A deliberately varied first pilot. The builder falls back to catalogue
# candidates if one of these cannot be rendered cleanly.
PILOT_IDS: dict[int, list[str]] = {
    1: ["169", "228", "332", "078", "261", "221", "062", "240", "304", "120"],
    2: ["037", "054", "194", "295", "031", "096", "154", "319", "217", "222"],
}

# The Open Hymnal complexity rating is an editorial bucket, not a validated
# sight-reading grade. Present the pilot as neutral groups rather than levels.


def slugify(text: str) -> str:
    text = unicodedata.normalize("NFKD", text)
    text = text.encode("ascii", "ignore").decode("ascii")
    text = text.lower().replace("&", " and ")
    text = re.sub(r"[^a-z0-9]+", "-", text).strip("-")
    return (text[:60].rstrip("-") or "piece")


def _candidate_pool(
    pieces: list[Piece],
    level: int,
    *,
    exclude_ids: set[str],
    seen_titles: set[tuple[str, str]],
    min_bars: int = config.PILOT_MIN_BARS,
    max_bars: int = config.PILOT_MAX_BARS,
) -> list[Piece]:
    pool: list[Piece] = []
    seen = set(seen_titles)
    for piece in pieces:
        if piece.id in exclude_ids:
            continue
        if piece.complexity != level or piece.layout != "satb":
            continue
        if piece.meter in ("none", "") or not re.fullmatch(r"\d+/\d+", piece.meter):
            continue
        if not (min_bars <= piece.bars <= max_bars):
            continue
        title_key = (piece.title.strip().lower(), piece.tune.strip().lower())
        if title_key in seen:
            continue
        seen.add(title_key)
        pool.append(piece)
    pool.sort(key=lambda p: (abs(p.bars - 16), p.id))
    return pool


def _build_one(
    piece: Piece,
    level: int,
    source_dir: Path,
    pilot_dir: Path,
    level_dir: Path,
    work_root: Path,
    target_key: str,
    *,
    bar_numbers: bool = True,
) -> tuple[dict | None, list[str]]:
    source_path = source_dir / piece.filename
    stem = f"{piece.id}-{slugify(piece.title)}"
    work_dir = ensure_dir(work_root / stem)
    group_label = config.GROUP_LABELS[level]
    reasons: list[str] = []

    try:
        source_text = read_text(source_path)
        notes = notes_in_voice(source_text)
        voices = notes_by_voice(source_text)
        shift, rationale = choose_shift(
            piece.original_key, notes, target_key=target_key, voices=voices
        )

        raw_transposed = work_dir / f"{stem}-transposed.abc"
        transpose_abc(source_path, raw_transposed, shift)
        transposed_text = read_text(raw_transposed)
        render_abc = work_dir / f"{stem}-render.abc"
        render_abc.write_text(
            clean_abc_for_conversion(transposed_text),
            encoding="latin-1",
        )

        footer = f"OH {piece.id} | Group {group_label} | {target_key} major"
        result = None
        staff_size = 19
        for staff_size in (19, 18, 17):
            result = render_piece(
                render_abc,
                level_dir,
                stem,
                renderer="lilypond",
                bars=piece.bars,
                key=target_key,
                meter=piece.meter,
                footer=footer,
                staff_size=staff_size,
                work_dir=work_dir,
                bar_numbers=bar_numbers,
            )
            if result.page_count == 1 and not result.pdf_warnings:
                break

        assert result is not None
        if result.page_count != 1:
            reasons.append(f"{result.page_count} pages at best")
        if result.pdf_warnings:
            reasons.extend(result.pdf_warnings)

        xml_files = sorted((work_dir / "xml").glob("*.xml"))
        duration_issues = measure_duration_issues(xml_files[0]) if xml_files else []
        if not xml_files:
            reasons.append("no MusicXML produced")
        else:
            for issue in duration_issues[:6]:
                reasons.append(
                    f"measure {issue['measure']} ({issue['part']}) has "
                    f"{issue['actual']} duration units, expected {issue['expected']}"
                )
            if len(duration_issues) > 6:
                reasons.append(f"... and {len(duration_issues) - 6} more duration issues")

        if reasons:
            (level_dir / f"{stem}.pdf").unlink(missing_ok=True)
            (level_dir / f"{stem}.mid").unlink(missing_ok=True)
            shutil.rmtree(work_dir, ignore_errors=True)
            return None, reasons

        pdf_path = level_dir / f"{stem}.pdf"
        midi_path = level_dir / f"{stem}.mid"
        pdf_info = file_info(pdf_path)
        midi_info = file_info(midi_path) if midi_path.exists() else None

        entry = {
            "id": piece.id,
            "title": piece.title,
            "tune": piece.tune,
            "composer": piece.composer,
            "author": piece.author,
            "original_key": piece.original_key,
            "target_key": target_key,
            "group": group_label,
            "catalogue_complexity": piece.complexity,
            "meter": piece.meter,
            "bars": piece.bars,
            "shift": shift,
            "rationale": rationale,
            "staff_size": staff_size,
            "page_count": result.page_count,
            "pdf": str(pdf_path.relative_to(pilot_dir)),
            "midi": str(midi_path.relative_to(pilot_dir)) if midi_info else None,
            "pdf_sha256": pdf_info["sha256"],
            "pdf_size": pdf_info["size"],
            "midi_sha256": midi_info["sha256"] if midi_info else None,
            "midi_size": midi_info["size"] if midi_info else None,
            "pdf_warnings": result.pdf_warnings,
            "midi_warnings": result.midi_warnings,
            "duration_issues": duration_issues,
        }
        return entry, []
    except Exception as exc:  # noqa: BLE001 - one bad piece must not stop the pilot
        (level_dir / f"{stem}.pdf").unlink(missing_ok=True)
        (level_dir / f"{stem}.mid").unlink(missing_ok=True)
        shutil.rmtree(work_dir, ignore_errors=True)
        return None, [f"{type(exc).__name__}: {exc}"]


def _write_manifest(pilot_dir: Path, manifest: dict) -> None:
    (pilot_dir / "manifest.json").write_text(
        json.dumps(manifest, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )

    fields = [
        "group",
        "catalogue_complexity",
        "id",
        "title",
        "tune",
        "composer",
        "author",
        "original_key",
        "target_key",
        "meter",
        "bars",
        "shift",
        "page_count",
        "pdf",
        "midi",
        "pdf_sha256",
        "midi_sha256",
    ]
    with (pilot_dir / "manifest.csv").open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        for entry in manifest["pieces"]:
            writer.writerow({field: entry.get(field) for field in fields})


def _link(path: str, label: str) -> str:
    return f'<a href="{html.escape(path)}">{label}</a>'


def _write_index(pilot_dir: Path, manifest: dict) -> None:
    rows_by_group: dict[str, list[dict]] = {}
    for entry in manifest["pieces"]:
        rows_by_group.setdefault(entry["group"], []).append(entry)

    sections: list[str] = []
    for group in sorted(rows_by_group):
        rows = sorted(rows_by_group[group], key=lambda entry: entry["id"])
        body_rows: list[str] = []
        for entry in rows:
            midi_cell = _link(entry["midi"], "MIDI") if entry.get("midi") else ""
            body_rows.append(
                "<tr>"
                f"<td>{html.escape(entry['id'])}</td>"
                f"<td>{html.escape(entry['title'])}</td>"
                f"<td>{html.escape(entry['original_key'])}</td>"
                f"<td>{html.escape(entry['meter'])}</td>"
                f"<td>{entry['bars']}</td>"
                f"<td>{_link(entry['pdf'], 'PDF')}</td>"
                f"<td>{midi_cell}</td>"
                "</tr>"
            )
        body = "\n".join(body_rows)
        sections.append(
            f"<h2>Group {group}</h2>\n"
            "<table>\n"
            "<thead><tr><th>No.</th><th>Title</th><th>Original key</th>"
            "<th>Metre</th><th>Bars</th><th>Score</th><th>MIDI</th></tr></thead>\n"
            f"<tbody>\n{body}\n</tbody>\n</table>"
        )

    document = f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>C-major sight-reading pilot</title>
<style>
body {{ font-family: Georgia, serif; max-width: 70rem; margin: 2rem auto; padding: 0 1rem; color: #222; }}
h1 {{ margin-bottom: .25rem; }}
p.lede {{ color: #555; margin-top: 0; }}
table {{ border-collapse: collapse; width: 100%; margin: 1rem 0 2rem; }}
th, td {{ text-align: left; border-bottom: 1px solid #ddd; padding: .35rem .5rem; }}
th {{ background: #f4f4f4; }}
a {{ color: #0645ad; }}
@media print {{ body {{ margin: 0; }} a {{ color: inherit; text-decoration: none; }} }}
</style>
</head>
<body>
<h1>C-major sight-reading pilot</h1>
<p class="lede">Look briefly, play through once, move on. Scores are one page each, with title and lyrics hidden.</p>
{''.join(sections)}
</body>
</html>
"""
    (pilot_dir / "index.html").write_text(document, encoding="utf-8")


def _write_readme(pilot_dir: Path, manifest: dict) -> None:
    counts: dict[str, int] = {}
    for entry in manifest["pieces"]:
        counts[entry["group"]] = counts.get(entry["group"], 0) + 1
    count_text = ", ".join(f"Group {group}: {counts[group]}" for group in sorted(counts))
    text = f"""# C-major sight-reading pilot

{len(manifest['pieces'])} pieces ({count_text}), selected from the Open Hymnal
ABC corpus and transposed to C major.

The groups are editorial buckets based on the Open Hymnal complexity rating,
not a validated order of sight-reading difficulty.

## How to use

- Open a PDF from `group-a/` or `group-b/`, or start from `index.html`.
- Each score is one A4 page, full SATB, with title, composer and lyrics hidden.
- Bars are numbered; the footer identifies the piece, group and key.
- Suggested loop: look briefly, play through once, move on. There is no timer
  or accuracy checker.

`manifest.csv` lists the pieces and their original keys/metres. `manifest.json`
adds hashes and metadata. The `work/` directory contains the intermediate ABC,
MusicXML and LilyPond sources for inspection. `known-issues.json` records
candidates excluded by the duration check.

Minor-key repertoire is deferred: the source corpus contains no minor-key
pieces.
"""
    (pilot_dir / "README.md").write_text(text, encoding="utf-8")


def build_pilot(
    source_dir: Path,
    build_dir: Path,
    *,
    target_key: str = "C",
    per_group: int = 10,
    bar_numbers: bool = True,
) -> dict:
    pieces = scan(source_dir)
    by_id = {piece.id: piece for piece in pieces}
    pilot_dir = build_dir / "pilot"

    # Clear generated pilot assets so a rebuild cannot leave stale scores behind,
    # while preserving anything else the user may have put in this directory.
    if pilot_dir.exists():
        for name in (
            "level-1",
            "level-2",
            "group-a",
            "group-b",
            "work",
            "manifest.json",
            "manifest.csv",
            "index.html",
            "README.md",
            "selection-report.json",
            "known-issues.json",
            "build-info.json",
        ):
            path = pilot_dir / name
            if path.is_dir():
                shutil.rmtree(path)
            elif path.exists():
                path.unlink()

    pilot_dir = ensure_dir(pilot_dir)
    work_root = ensure_dir(pilot_dir / "work")

    selected: list[dict] = []
    rejected: list[dict] = []
    selected_ids: set[str] = set()

    for level in config.PILOT_GROUPS:
        group_label = config.GROUP_LABELS[level]
        level_dir = ensure_dir(pilot_dir / f"group-{group_label.lower()}")
        preferred = [
            by_id[piece_id]
            for piece_id in PILOT_IDS.get(level, [])
            if piece_id in by_id and by_id[piece_id].complexity == level
        ]
        preferred_ids = {piece.id for piece in preferred}
        seen_titles = {
            (piece.title.strip().lower(), piece.tune.strip().lower())
            for piece in preferred
        }
        pool = _candidate_pool(
            pieces,
            level,
            exclude_ids=preferred_ids | selected_ids,
            seen_titles=seen_titles,
        )
        queue = preferred + pool

        built = 0
        for piece in queue:
            if built >= per_group:
                break
            if piece.id in selected_ids:
                continue
            entry, reasons = _build_one(
                piece,
                level,
                source_dir,
                pilot_dir,
                level_dir,
                work_root,
                target_key,
                bar_numbers=bar_numbers,
            )
            if entry is None:
                rejected.append({"id": piece.id, "group": group_label, "reasons": reasons})
                continue
            selected.append(entry)
            selected_ids.add(piece.id)
            built += 1

        if built < per_group:
            raise SystemExit(
                f"only built {built}/{per_group} Group {group_label} pieces; "
                f"see {pilot_dir / 'selection-report.json'}"
            )

    selected.sort(key=lambda entry: (entry["group"], entry["id"]))
    manifest = {
        "schema": 1,
        "target_key": target_key,
        "per_group": per_group,
        "pieces": selected,
    }
    _write_manifest(pilot_dir, manifest)
    _write_index(pilot_dir, manifest)
    _write_readme(pilot_dir, manifest)

    selection_report = {
        "preferred": PILOT_IDS,
        "selected": [entry["id"] for entry in selected],
        "rejected": rejected,
    }
    (pilot_dir / "selection-report.json").write_text(
        json.dumps(selection_report, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    known_issues = {
        "note": (
            "Candidates excluded by the measure-duration check. These may be "
            "source errors or converter issues; revisit separately."
        ),
        "pieces": rejected,
    }
    (pilot_dir / "known-issues.json").write_text(
        json.dumps(known_issues, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )

    info = buildinfo.collect(
        source_dir,
        extra={
            "command": "pilot",
            "target_key": target_key,
            "piece_count": len(selected),
        },
    )
    buildinfo.write(pilot_dir, info)

    print(f"Pilot: {len(selected)} pieces in {pilot_dir}")
    for level in config.PILOT_GROUPS:
        group_label = config.GROUP_LABELS[level]
        group_pieces = [entry for entry in selected if entry["group"] == group_label]
        print(f"  Group {group_label}: {len(group_pieces)} pieces")
    print(f"  Index: {pilot_dir / 'index.html'}")
    print(f"  Manifest: {pilot_dir / 'manifest.csv'}")
    if rejected:
        print(f"  Rejected: {len(rejected)} candidate(s); see selection-report.json")
    return manifest
