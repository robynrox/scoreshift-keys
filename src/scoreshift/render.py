"""Render ABC to PDF, MIDI and preview images."""

from __future__ import annotations

import os
import re
from dataclasses import dataclass, field
from pathlib import Path

from .abc import read_text
from .lilypond import render_pdf_lilypond
from .process import CommandResult, diagnostics, run
from .util import ensure_dir, file_info


@dataclass
class RenderResult:
    pdf: Path
    ps: Path | None
    midi: Path | None
    page_count: int | None
    commands: list[dict] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    pdf_warnings: list[str] = field(default_factory=list)
    midi_warnings: list[str] = field(default_factory=list)
    pdf_info: dict | None = None
    midi_info: dict | None = None


def _run_checked(args: list[str], commands: list[dict], warnings: list[str]) -> CommandResult:
    result = run(args)
    commands.append(result.as_dict())
    found = diagnostics(result.stdout) + diagnostics(result.stderr)
    if found:
        warnings.extend(found)
    elif result.stderr.strip():
        warnings.append(result.stderr.strip())
    return result


def render_pdf_abcm2ps(
    abc_path: Path, out_dir: Path, stem: str
) -> tuple[Path, Path, list[dict], list[str], int | None]:
    """Render ABC to a normalised PDF. Returns (pdf, ps, commands, warnings, pages)."""
    out_dir = ensure_dir(out_dir)
    ps_path = out_dir / f"{stem}.ps"
    raw_pdf = out_dir / f"{stem}.raw.pdf"
    pdf_path = out_dir / f"{stem}.pdf"
    commands: list[dict] = []
    warnings: list[str] = []

    _run_checked(["abcm2ps", "-O", str(ps_path), str(abc_path)], commands, warnings)
    if not ps_path.exists():
        raise RuntimeError(f"abcm2ps did not create {ps_path}")

    _run_checked(
        [
            "ps2pdf",
            "-dSAFER",
            "-dPDFSETTINGS=/prepress",
            "-dCompatibilityLevel=1.4",
            str(ps_path),
            str(raw_pdf),
        ],
        commands,
        warnings,
    )
    if not raw_pdf.exists():
        raise RuntimeError(f"ps2pdf did not create {raw_pdf}")

    # qpdf gives the PDF a content-derived document ID, which removes one
    # source of run-to-run variation.
    normalised = out_dir / f".{stem}.deterministic.pdf"
    _run_checked(
        ["qpdf", "--deterministic-id", str(raw_pdf), str(normalised)],
        commands,
        warnings,
    )
    os.replace(normalised, pdf_path)
    raw_pdf.unlink(missing_ok=True)

    page_count = None
    try:
        page_count = int(run(["qpdf", "--show-npages", str(pdf_path)]).stdout.strip())
    except Exception:  # noqa: BLE001 - page count is informational
        pass

    return pdf_path, ps_path, commands, warnings, page_count


def clean_abc_for_midi(text: str) -> str:
    """Strip decorations and ties that abc2midi does not need.

    The printed score keeps these marks; this only simplifies the optional
    reference MIDI and avoids abc2midi warnings on unusual tie patterns.
    """
    text = re.sub(r"![^!]*!", "", text)
    lines: list[str] = []
    for line in text.splitlines():
        if line.startswith("[V:") or line.startswith(" "):
            # The corpus uses G/.-G/ for a staccato/tied eighth-note pair.
            # abc2midi does not parse the '/.' form; abc2abc normalises it to
            # two ordinary eighths, which is what we want for playback.
            line = line.replace("/.", "/").replace("-", " ")
        lines.append(line)
    return "\n".join(lines).rstrip() + "\n"


def render_midi(abc_path: Path, out_dir: Path, stem: str) -> tuple[Path | None, list[dict], list[str]]:
    out_dir = ensure_dir(out_dir)
    midi_path = out_dir / f"{stem}.mid"
    midi_abc = out_dir / f".{stem}-midi.abc"
    midi_abc.write_text(clean_abc_for_midi(read_text(abc_path)), encoding="latin-1")
    commands: list[dict] = []
    warnings: list[str] = []

    try:
        result = run(["abc2midi", str(midi_abc), "-o", str(midi_path)], check=False)
    finally:
        midi_abc.unlink(missing_ok=True)

    commands.append(result.as_dict())
    found = diagnostics(result.stdout) + diagnostics(result.stderr)
    if found:
        warnings.extend(found)
    elif result.stderr.strip():
        warnings.append(result.stderr.strip())
    if not midi_path.exists():
        warnings.append(f"abc2midi did not create {midi_path}")
        return None, commands, warnings
    if result.returncode != 0:
        warnings.append(f"abc2midi exited {result.returncode}; MIDI may be incomplete")
    return midi_path, commands, warnings


def render_piece(
    abc_path: Path,
    out_dir: Path,
    stem: str,
    *,
    make_midi: bool = True,
    renderer: str = "lilypond",
    bars: int = 0,
    key: str = "C",
    meter: str = "",
    footer: str = "",
    staff_size: int = 19,
    work_dir: Path | None = None,
    bar_numbers: bool = True,
) -> RenderResult:
    if renderer == "lilypond":
        pdf, commands, warnings, pages = render_pdf_lilypond(
            abc_path,
            out_dir,
            stem,
            bars=bars,
            key=key,
            meter=meter,
            footer=footer,
            staff_size=staff_size,
            work_dir=work_dir,
            bar_numbers=bar_numbers,
        )
        ps = None
    elif renderer == "abcm2ps":
        pdf, ps, commands, warnings, pages = render_pdf_abcm2ps(abc_path, out_dir, stem)
    else:
        raise ValueError(f"unknown renderer: {renderer!r}")

    pdf_warnings = list(warnings)
    midi = None
    midi_info = None
    midi_warnings: list[str] = []
    if make_midi:
        midi, midi_commands, midi_warnings = render_midi(abc_path, out_dir, stem)
        commands.extend(midi_commands)
        warnings.extend(midi_warnings)
        if midi:
            midi_info = file_info(midi)

    return RenderResult(
        pdf=pdf,
        ps=ps,
        midi=midi,
        page_count=pages,
        commands=commands,
        warnings=warnings,
        pdf_warnings=pdf_warnings,
        midi_warnings=midi_warnings,
        pdf_info=file_info(pdf),
        midi_info=midi_info,
    )


def pdf_to_pngs(
    pdf_path: Path, out_dir: Path, stem: str, *, dpi: int = 120
) -> list[Path]:
    """Render every page of a PDF to PNG."""
    out_dir = ensure_dir(out_dir)
    pattern = out_dir / f"{stem}-page-%d.png"
    result = run(
        [
            "gs",
            "-q",
            "-dSAFER",
            "-dBATCH",
            "-dNOPAUSE",
            "-sDEVICE=png16m",
            f"-r{dpi}",
            f"-sOutputFile={pattern}",
            str(pdf_path),
        ],
        check=False,
    )
    if result.returncode != 0:
        return []
    pages = list(out_dir.glob(f"{stem}-page-*.png"))

    def page_number(path: Path) -> int:
        match = re.search(r"-page-(\d+)\.png$", path.name)
        return int(match.group(1)) if match else 0

    return sorted(pages, key=page_number)


def pdf_to_png(pdf_path: Path, out_dir: Path, stem: str, *, dpi: int = 120) -> Path | None:
    """Render page 1 of a PDF to PNG for quick visual inspection."""
    pages = pdf_to_pngs(pdf_path, out_dir, stem, dpi=dpi)
    return pages[0] if pages else None
