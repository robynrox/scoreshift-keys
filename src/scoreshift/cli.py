"""Command-line entry point."""

from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path

from . import __version__, config
from .abc import notes_by_voice, notes_in_voice, read_text
from .catalog import scan, summary
from .keys import KEY_SLUGS, key_slug
from .lilypond import clean_abc_for_conversion
from .pilot import slugify
from .render import pdf_to_png, render_piece
from .spike import run_spike
from .transpose import choose_shift, transpose_abc
from .util import ensure_dir, sha256


def _catalog(args: argparse.Namespace) -> int:
    pieces = scan(args.source)
    if not pieces:
        raise SystemExit(f"no ABC files found in {args.source}")

    args.build.mkdir(parents=True, exist_ok=True)
    payload = {
        "summary": summary(pieces),
        "pieces": [piece.to_dict() for piece in pieces],
    }
    json_path = args.build / "catalog.json"
    json_path.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")

    csv_path = args.build / "catalog.csv"
    fields = [
        "id",
        "filename",
        "title",
        "tune",
        "composer",
        "author",
        "meter",
        "original_key",
        "complexity",
        "category",
        "layout",
        "voice_count",
        "bars",
        "tempo",
        "has_lyrics",
        "shortest_note",
        "shortest_note_name",
        "rhythm_level",
        "rhythm_label",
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
    ]
    with csv_path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        for piece in pieces:
            row = piece.to_dict()
            writer.writerow({field: row[field] for field in fields})

    s = payload["summary"]
    print(f"Wrote {len(pieces)} pieces to {json_path} and {csv_path}")
    print(f"  keys: {s['keys']}")
    print(f"  complexity: {s['complexity']}")
    print(f"  layouts: {s['layouts']}")
    print(f"  rhythm levels: {s['rhythms']}")
    print(f"  difficulty bands: {s['difficulty_bands']}")
    print(f"  with lyrics: {s['with_lyrics']}")
    return 0


def _spike(args: argparse.Namespace) -> int:
    run_spike(
        args.source,
        args.build,
        args.id,
        target_key=args.target_key,
        scale=args.scale,
        override_shift=args.shift,
        bar_numbers=args.bar_numbers,
    )
    return 0


def _build(args: argparse.Namespace) -> int:
    if args.library:
        from .library import build_library

        keys = (
            [key.strip() for key in args.keys.split(",") if key.strip()]
            if args.keys
            else None
        )
        build_library(
            args.source,
            args.build,
            target_keys=keys,
            jobs=args.jobs,
            resume=args.resume,
        )
        return 0

    if not args.pilot:
        raise SystemExit("Use --pilot or --library.")
    from .pilot import build_pilot

    build_pilot(
        args.source,
        args.build,
        target_key=args.key,
        per_group=args.per_group,
        bar_numbers=args.bar_numbers,
    )
    return 0


def _enrich(args: argparse.Namespace) -> int:
    from .library import enrich_library

    enrich_library(args.source, args.build)
    return 0


def _symbolic(args: argparse.Namespace) -> int:
    from .symbolic import build_symbolic

    build_symbolic(args.source, args.build, jobs=args.jobs)
    return 0


def _render(args: argparse.Namespace) -> int:
    if args.key not in KEY_SLUGS:
        raise SystemExit(f"unknown key: {args.key}")
    pieces = scan(args.source)
    piece = next((entry for entry in pieces if entry.id == args.id), None)
    if piece is None:
        raise SystemExit(f"piece {args.id!r} not found")

    stem = f"{piece.id}-{slugify(piece.title)}"
    out_dir = ensure_dir(args.build / "single" / key_slug(args.key))
    work_dir = ensure_dir(out_dir / "work" / stem)

    source_path = args.source / piece.filename
    source_text = read_text(source_path)
    notes = notes_in_voice(source_text)
    voices = notes_by_voice(source_text)
    shift, rationale = choose_shift(
        piece.original_key, notes, target_key=args.key, voices=voices
    )
    raw_transposed = work_dir / f"{stem}-transposed.abc"
    transpose_abc(source_path, raw_transposed, shift, expected_key=args.key)
    render_abc = work_dir / f"{stem}-render.abc"
    render_abc.write_text(
        clean_abc_for_conversion(read_text(raw_transposed)),
        encoding="latin-1",
    )

    result = render_piece(
        render_abc,
        out_dir,
        stem,
        renderer="lilypond",
        bars=piece.bars,
        key=args.key,
        meter=piece.meter,
        footer=f"OH {piece.id} | Level {piece.rhythm_level} | {args.key} major",
        staff_size=19,
        work_dir=work_dir,
        bar_numbers=True,
    )
    png = pdf_to_png(result.pdf, out_dir, stem, dpi=150)
    print(f"Single piece: {piece.id} {piece.title}")
    print(f"  {piece.original_key} -> {args.key} ({shift:+d}); {rationale}")
    print(f"  PDF: {result.pdf}")
    print(f"  MIDI: {result.midi}")
    if png:
        print(f"  PNG: {png}")
    if result.page_count != 1:
        print(f"  warning: {result.page_count} pages")
    for warning in result.warnings:
        print(f"  warning: {warning}")
    return 0


def _verify(args: argparse.Namespace) -> int:
    checked = 0
    failures: list[str] = []

    reports = sorted((args.build / "spike").glob("*/spike-report.json"))
    for report_path in reports:
        report = json.loads(report_path.read_text(encoding="utf-8"))
        for name, value in report.get("outputs", {}).items():
            if not isinstance(value, dict) or "path" not in value or "sha256" not in value:
                continue
            path = Path(value["path"])
            if not path.exists():
                failures.append(f"{name}: missing {path}")
                continue
            actual = sha256(path)
            if actual != value["sha256"]:
                failures.append(f"{name}: hash mismatch for {path}")
            else:
                checked += 1

    pilot_manifest = args.build / "pilot" / "manifest.json"
    if pilot_manifest.exists():
        manifest = json.loads(pilot_manifest.read_text(encoding="utf-8"))
        pilot_dir = pilot_manifest.parent
        for entry in manifest.get("pieces", []):
            for kind in ("pdf", "midi"):
                relative = entry.get(kind)
                expected = entry.get(f"{kind}_sha256")
                if not relative or not expected:
                    continue
                path = pilot_dir / relative
                if not path.exists():
                    failures.append(f"pilot {entry.get('id')}: missing {path}")
                    continue
                actual = sha256(path)
                if actual != expected:
                    failures.append(f"pilot {entry.get('id')}: hash mismatch for {path}")
                else:
                    checked += 1

    library_manifest = args.build / "library" / "manifest.json"
    if library_manifest.exists():
        manifest = json.loads(library_manifest.read_text(encoding="utf-8"))
        library_dir = library_manifest.parent
        for key_entry in manifest.get("keys", []):
            for entry in key_entry.get("pieces", []):
                label = f"library {entry.get('id')} {entry.get('target_key')}"
                checks: list[tuple[str, str]] = []
                for kind in ("pdf", "midi"):
                    if entry.get(kind) and entry.get(f"{kind}_sha256"):
                        checks.append((entry[kind], entry[f"{kind}_sha256"]))

                for relative, expected in checks:
                    path = library_dir / relative
                    if not path.exists():
                        failures.append(f"{label}: missing {path}")
                        continue
                    actual = sha256(path)
                    if actual != expected:
                        failures.append(f"{label}: hash mismatch for {path}")
                    else:
                        checked += 1

    if failures:
        for failure in failures:
            print(f"FAIL {failure}")
        return 1
    if checked == 0:
        raise SystemExit("nothing to verify yet")
    print(f"Verified {checked} output file(s) against their recorded SHA-256 hashes.")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="scoreshift",
        description="Build sight-reading practice material from ABC notation.",
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    parser.add_argument("--source", type=Path, default=config.SOURCE_DIR, help="ABC source directory")
    parser.add_argument("--build", type=Path, default=config.BUILD_DIR, help="output directory")

    subparsers = parser.add_subparsers(dest="command", required=True)

    catalog_parser = subparsers.add_parser("catalog", help="scan the ABC corpus into a catalogue")
    catalog_parser.set_defaults(func=_catalog)

    spike_parser = subparsers.add_parser("spike", help="transpose and render one test piece")
    spike_parser.add_argument("--id", default="027", help="piece number, e.g. 027")
    spike_parser.add_argument("--target-key", default="C", help="target key (default C)")
    spike_parser.add_argument(
        "--scale",
        type=float,
        default=config.SCORE_SCALE,
        help="reference-score scale factor (the LilyPond PDF uses staff size 19)",
    )
    spike_parser.add_argument(
        "--shift", type=int, default=None, help="override the automatically chosen semitone shift"
    )
    spike_parser.add_argument(
        "--no-bar-numbers",
        dest="bar_numbers",
        action="store_false",
        help="hide bar numbers on the score",
    )
    spike_parser.set_defaults(func=_spike, bar_numbers=True)

    build_parser = subparsers.add_parser("build", help="build a library or pilot batch")
    build_parser.add_argument("--key", default="C", help="target key for the pilot (default C)")
    build_parser.add_argument("--pilot", action="store_true", help="build the 20-piece pilot")
    build_parser.add_argument(
        "--library", action="store_true", help="build the multi-key library and app"
    )
    build_parser.add_argument(
        "--keys",
        default=None,
        help="comma-separated keys for --library (default: all 12 major keys)",
    )
    build_parser.add_argument(
        "--jobs",
        type=int,
        default=0,
        help="parallel workers for --library (0 = auto, up to 8)",
    )
    build_parser.add_argument(
        "--resume",
        action="store_true",
        help="reuse existing PDFs in --library instead of re-rendering them",
    )
    build_parser.add_argument(
        "--per-group",
        type=int,
        default=config.PILOT_PER_GROUP,
        help="pieces per group for the pilot (default 10)",
    )
    build_parser.add_argument(
        "--no-bar-numbers",
        dest="bar_numbers",
        action="store_false",
        help="hide bar numbers on the scores",
    )
    build_parser.set_defaults(func=_build, bar_numbers=True)

    verify_parser = subparsers.add_parser("verify", help="verify a build against its recorded hashes")
    verify_parser.set_defaults(func=_verify)

    enrich_parser = subparsers.add_parser(
        "enrich", help="add objective difficulty scores to an existing library"
    )
    enrich_parser.set_defaults(func=_enrich)

    symbolic_parser = subparsers.add_parser(
        "symbolic", help="build the original-key MusicXML/MIDI corpus for the PWA"
    )
    symbolic_parser.add_argument(
        "--jobs",
        type=int,
        default=0,
        help="parallel workers (0 = auto, up to 8)",
    )
    symbolic_parser.set_defaults(func=_symbolic)

    render_parser = subparsers.add_parser(
        "render", help="render a single piece in a chosen key for inspection"
    )
    render_parser.add_argument("--id", required=True, help="piece number, e.g. 031")
    render_parser.add_argument("--key", default="C", help="target key (default C)")
    render_parser.set_defaults(func=_render)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
