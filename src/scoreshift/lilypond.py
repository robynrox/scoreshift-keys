"""Render ABC to a clean LilyPond score.

ABC is transposed first, then converted to MusicXML with the vendored
``abc2xml`` tool.  ``musicxml2ly`` turns that into LilyPond input, and a small
post-processor replaces the generated title/lyrics/paper layout with a clean
sight-reading score: A4, two staves, a piano brace, no title or lyrics, and a
small identifying footer.
"""

from __future__ import annotations

import math
import os
import re
import sys
import xml.etree.ElementTree as ET
from fractions import Fraction
from pathlib import Path

from .abc import read_text
from .process import CommandResult, diagnostics, run
from .util import ensure_dir, file_info

LILYPOND_KEYS = {
    "C": "c",
    "G": "g",
    "D": "d",
    "A": "a",
    "E": "e",
    "B": "b",
    "F": "f",
    "Bb": "bes",
    "Eb": "ees",
    "Ab": "aes",
    "Db": "des",
    "F#": "fis",
    "FC": "f",
}

# Directives and text fields that should not reach abc2xml.
_DROP_FIELDS = (
    "T:",
    "C:",
    "S:",
    "w:",
    "W:",
    "P:",
    "%%text",
    "%%center",
    "%%title",
    "%%subtitle",
    "%%composer",
    "%%footer",
    "%%header",
)

_KEEP_DIRECTIVES = ("%%staves", "%%score")

_CUSTOM_DECORATIONS = ("!sintro!", "!eintro!")


def vendor_abc2xml() -> Path:
    vendor = Path(os.environ.get("SCORESHIFT_VENDOR", "/work/vendor"))
    path = vendor / "abc2xml" / "abc2xml.py"
    if not path.exists():
        raise FileNotFoundError(f"vendored abc2xml not found at {path}")
    return path


def _strip_inline_comment(line: str) -> str:
    in_quotes = False
    for index, char in enumerate(line):
        if char == '"':
            in_quotes = not in_quotes
        elif char == "%" and not in_quotes:
            return line[:index]
    return line


def clean_abc_for_conversion(text: str) -> str:
    """Remove presentation-only fields and unsupported directives for abc2xml."""
    kept: list[str] = []
    for raw_line in text.splitlines():
        raw = raw_line.rstrip()
        # Directives such as %%staves begin with %, so do not treat them as
        # inline comments. Ordinary ABC fields may have a trailing comment.
        line = raw if raw.lstrip().startswith("%%") else _strip_inline_comment(raw).rstrip()
        stripped = line.lstrip()
        if not stripped:
            continue
        if stripped.startswith(_DROP_FIELDS):
            continue
        if stripped.startswith("%"):
            # Keep only the staff/score grouping directives that abc2xml uses.
            if not stripped.lower().startswith(_KEEP_DIRECTIVES):
                continue
        for decoration in _CUSTOM_DECORATIONS:
            line = line.replace(decoration, "")
        kept.append(line)
    return "\n".join(kept).rstrip() + "\n"


def abc_to_musicxml(abc_path: Path, out_dir: Path) -> tuple[Path, CommandResult, list[str]]:
    out_dir = ensure_dir(out_dir)
    result = run(
        [sys.executable, str(vendor_abc2xml()), "-o", str(out_dir), str(abc_path)],
        check=False,
    )
    warnings = diagnostics(result.stdout) + diagnostics(result.stderr)
    xml_files = sorted(out_dir.glob("*.xml"))
    if not xml_files:
        raise RuntimeError(
            f"abc2xml produced no MusicXML for {abc_path}; "
            f"stdout:\n{result.stdout}\nstderr:\n{result.stderr}"
        )
    if result.returncode != 0:
        warnings.append(f"abc2xml exited {result.returncode}")
    return xml_files[0], result, warnings


def _measure_duration(measure: ET.Element) -> int:
    position = 0
    maximum = 0
    for element in measure:
        if element.tag == "note":
            if element.find("chord") is not None:
                continue
            duration = element.find("duration")
            if duration is not None:
                position += int(duration.text)
                maximum = max(maximum, position)
        elif element.tag == "backup":
            duration = element.find("duration")
            if duration is not None:
                position -= int(duration.text)
        elif element.tag == "forward":
            duration = element.find("duration")
            if duration is not None:
                position += int(duration.text)
                maximum = max(maximum, position)
    return maximum


def mark_pickup_measures(xml_path: Path) -> bool:
    """Mark a short first measure as implicit so musicxml2ly emits \\partial.

    abc2xml leaves a genuine anacrusis as a short first measure. Without the
    implicit flag, musicxml2ly pads it with rests to a full bar, which makes the
    pickup look like a complete measure.
    """
    tree = ET.parse(xml_path)
    root = tree.getroot()
    changed = False

    for part in root.findall("part"):
        measure = part.find("measure")
        if measure is None:
            continue
        attributes = measure.find("attributes")
        if attributes is None:
            continue
        divisions_element = attributes.find("divisions")
        time_element = attributes.find("time")
        if divisions_element is None or time_element is None:
            continue
        beats_element = time_element.find("beats")
        beat_type_element = time_element.find("beat-type")
        if beats_element is None or beat_type_element is None:
            continue

        divisions = int(divisions_element.text)
        beats = int(beats_element.text)
        beat_type = int(beat_type_element.text)
        expected = Fraction(beats * 4, beat_type) * divisions
        actual = _measure_duration(measure)
        if actual < expected:
            measure.set("implicit", "yes")
            changed = True

    if changed:
        tree.write(xml_path, encoding="utf-8", xml_declaration=True)
    return changed


def dedupe_right_barlines(xml_path: Path) -> bool:
    """Keep one right barline per measure.

    abc2xml can emit a right barline after every voice. That makes
    musicxml2ly split a final chord into sequential notes (for example the
    closing bass octave in piece 059).
    """
    tree = ET.parse(xml_path)
    root = tree.getroot()
    changed = False
    meaningful = ("repeat", "ending", "fermata")

    for part in root.findall("part"):
        for measure in part.findall("measure"):
            bars = [
                bar
                for bar in measure.findall("barline")
                if bar.get("location") == "right"
            ]
            if len(bars) <= 1:
                continue
            keep = bars[-1]
            existing = {
                (child.tag, tuple(sorted(child.attrib.items())))
                for child in keep
                if child.tag in meaningful
            }
            for bar in bars[:-1]:
                for child in list(bar):
                    if child.tag in meaningful:
                        key = (child.tag, tuple(sorted(child.attrib.items())))
                        if key not in existing:
                            keep.append(child)
                            existing.add(key)
                measure.remove(bar)
            changed = True

    if changed:
        tree.write(xml_path, encoding="utf-8", xml_declaration=True)
    return changed


def measure_duration_issues(xml_path: Path) -> list[dict]:
    """Flag measures that do not add up, allowing a pickup/final-bar pair."""
    tree = ET.parse(xml_path)
    root = tree.getroot()
    issues: list[dict] = []

    for part in root.findall("part"):
        part_id = part.get("id")
        divisions = beats = beat_type = None
        durations: list[tuple[int, int, Fraction]] = []

        for measure in part.findall("measure"):
            attributes = measure.find("attributes")
            if attributes is not None:
                divisions_element = attributes.find("divisions")
                time_element = attributes.find("time")
                if divisions_element is not None:
                    divisions = int(divisions_element.text)
                if time_element is not None:
                    beats_element = time_element.find("beats")
                    beat_type_element = time_element.find("beat-type")
                    if beats_element is not None:
                        beats = int(beats_element.text)
                    if beat_type_element is not None:
                        beat_type = int(beat_type_element.text)
            if divisions is None or beats is None or beat_type is None:
                continue
            expected = Fraction(beats * 4, beat_type) * divisions
            durations.append((int(measure.get("number")), _measure_duration(measure), expected))

        if not durations:
            continue

        first = durations[0]
        last = durations[-1]
        pickup_pair = (
            first[1] < first[2]
            and last[1] < last[2]
            and first[1] + last[1] == first[2]
        )

        for number, actual, expected in durations:
            if actual == expected:
                continue
            if pickup_pair and (number == first[0] or number == last[0]):
                continue
            issues.append(
                {
                    "part": part_id,
                    "measure": number,
                    "actual": actual,
                    "expected": int(expected),
                }
            )

    return issues


def musicxml_to_lilypond(xml_path: Path, ly_path: Path) -> tuple[CommandResult, list[str]]:
    result = run(["musicxml2ly", "-o", str(ly_path), str(xml_path)], check=False)
    warnings = diagnostics(result.stdout) + diagnostics(result.stderr)
    if not ly_path.exists():
        raise RuntimeError(
            f"musicxml2ly produced no LilyPond for {xml_path}; "
            f"stdout:\n{result.stdout}\nstderr:\n{result.stderr}"
        )
    if result.returncode != 0:
        warnings.append(f"musicxml2ly exited {result.returncode}")
    return result, warnings


def replace_block(text: str, command: str, replacement: str) -> str:
    index = text.find(command)
    if index == -1:
        return text
    start = text.find("{", index)
    if start == -1:
        return text
    depth = 0
    for position in range(start, len(text)):
        char = text[position]
        if char == "{":
            depth += 1
        elif char == "}":
            depth -= 1
            if depth == 0:
                return text[:index] + replacement + text[position + 1 :]
    return text


def system_count_for_bars(bars: int) -> int:
    if bars <= 0:
        return 4
    return max(1, math.ceil(bars / 4))


def _staff(entries: list[tuple[str, str]], *, key: str, meter: str, clef: str) -> str:
    lines = [
        "    \\new Staff <<",
        "      \\mergeDifferentlyDottedOn",
        "      \\mergeDifferentlyHeadedOn",
        f"      \\clef {clef}",
        f"      \\key {key} \\major",
    ]
    if meter:
        lines.append(f"      \\time {meter}")
    for index, (voice_type, variable) in enumerate(entries):
        suffix = ' \\bar "|."' if index == 0 else ""
        lines.append(f"      \\new Voice {{ \\voice{voice_type} \\{variable}{suffix} }}")
    lines.append("    >>")
    return "\n".join(lines)


def clean_lilypond(
    text: str,
    *,
    footer: str,
    system_count: int,
    staff_size: int,
    key: str,
    meter: str,
    bar_numbers: bool = True,
    has_pickup: bool = False,
) -> str:
    # musicxml2ly emits explicit beam brackets. Around a single tied note
    # LilyPond draws these as ugly rectangular frames, so drop them.
    text = text.replace("[", "").replace("]", "")

    # musicxml2ly sometimes pads a lower voice before the final barline with a
    # rest, then puts the real final note in an extra measure after the final
    # barline. Turn that first barline into an ordinary barline and drop the
    # padding rest; the real final measure follows it.
    text = re.sub(
        r's[0-9.]+\s*\\bar\s+"\|\.\"(?=\s*\n\s*[^}\s])',
        " |",
        text,
    )

    # Remove all generated final barlines. _staff() adds one to the first voice
    # of each staff, which draws the final barline once for the whole staff.
    text = text.replace('\\bar "|."', "")

    # musicxml2ly emits \partial N | and then puts the pickup note after that
    # barline, leaving an empty partial measure. Remove that barline. The
    # measure numbers then shift by one, so drop the bar-number checks too.
    text = re.sub(r"(\\partial\s+[^\s|]+)\s*\|", r"\1", text)
    text = re.sub(r"\\barNumberCheck\s+#?\d+", "", text)

    voice_matches = re.findall(
        r'\\context\s+Voice\s*=\s*"[^"]+"\s*\{\s*\\voice(One|Two)\s+\\(\w+)\s*\}',
        text,
        re.S,
    )
    if len(voice_matches) != 4:
        raise ValueError(
            f"expected four SATB voices in LilyPond output, found {len(voice_matches)}"
        )

    lilypond_key = LILYPOND_KEYS.get(key, "c")
    time_signature = meter if re.fullmatch(r"\d+/\d+", meter or "") else ""

    layout_lines = [
        "  \\layout {",
        "    \\context {",
        "      \\Score",
        "      autoBeaming = ##f",
    ]
    if bar_numbers:
        visibility = (
            "first-bar-number-invisible-save-broken-bars"
            if has_pickup
            else "all-bar-numbers-visible"
        )
        layout_lines.extend(
            [
                f"      barNumberVisibility = #{visibility}",
                "      \\override BarNumber.break-visibility = #end-of-line-invisible",
                "      \\override BarNumber.padding = #1",
                "      \\override BarNumber.font-size = #-2",
            ]
        )
    layout_lines.extend(
        [
            "    }",
            "  }",
        ]
    )

    score = "\n".join(
        [
            "\\score {",
            "  \\new PianoStaff <<",
            _staff(voice_matches[:2], key=lilypond_key, meter=time_signature, clef="treble"),
            _staff(voice_matches[2:], key=lilypond_key, meter=time_signature, clef="bass"),
            "  >>",
            *layout_lines,
            "}",
        ]
    )

    footer_escaped = footer.replace("\\", "\\\\").replace('"', '\\"')
    header = "\\header {\n    tagline = \"%s\"\n}\n" % footer_escaped

    paper = """\\paper {
    paper-width = 210\\mm
    paper-height = 297\\mm
    top-margin = 12\\mm
    bottom-margin = 14\\mm
    left-margin = 15\\mm
    right-margin = 15\\mm
    indent = 0\\mm
    short-indent = 0\\mm
    ragged-right = ##f
    ragged-bottom = ##f
    print-page-number = ##f
    system-count = #%d
    system-system-spacing = #'((basic-distance . 26) (minimum-distance . 18) (padding . 2))
    staff-staff-spacing = #'((basic-distance . 9) (minimum-distance . 7) (padding . 2))
}
""" % system_count

    # Remove any paper/layout blocks generated by musicxml2ly. Depending on
    # the source ABC, musicxml2ly may emit no paper block at all, so we always
    # remove what is there and insert our own after the version line.
    text = replace_block(text, r"\paper", "")
    text = replace_block(text, r"\layout", "")
    text = replace_block(text, r"\header", header)
    text = replace_block(text, r"\score", score)

    text = re.sub(r"#\(set-global-staff-size[^\n]*\n", "", text)
    text = re.sub(
        r'(\\version\s+"[^"]+")',
        lambda match: match.group(1)
        + f"\n#(set-global-staff-size {staff_size})\n"
        + paper,
        text,
        count=1,
    )
    return text


def render_pdf_lilypond(
    abc_path: Path,
    out_dir: Path,
    stem: str,
    *,
    bars: int = 0,
    key: str = "C",
    meter: str = "",
    footer: str = "",
    staff_size: int = 19,
    work_dir: Path | None = None,
    bar_numbers: bool = True,
) -> tuple[Path, list[dict], list[str], int | None]:
    """Render ABC to a clean LilyPond PDF.

    Returns (pdf_path, commands, warnings, page_count).
    """
    out_dir = ensure_dir(out_dir)
    work = ensure_dir(work_dir or out_dir / f"{stem}-lilypond")

    conversion_abc = work / f"{stem}-conversion.abc"
    conversion_abc.write_text(
        clean_abc_for_conversion(read_text(abc_path)),
        encoding="latin-1",
    )

    xml_path, abc_result, abc_warnings = abc_to_musicxml(conversion_abc, work / "xml")
    dedupe_right_barlines(xml_path)
    has_pickup = mark_pickup_measures(xml_path)
    raw_ly = work / f"{stem}-raw.ly"
    ly_result, ly_warnings = musicxml_to_lilypond(xml_path, raw_ly)

    system_count = system_count_for_bars(bars)
    clean_ly = work / f"{stem}.ly"
    clean_ly.write_text(
        clean_lilypond(
            raw_ly.read_text(encoding="utf-8"),
            footer=footer,
            system_count=system_count,
            staff_size=staff_size,
            key=key,
            meter=meter,
            bar_numbers=bar_numbers,
            has_pickup=has_pickup,
        ),
        encoding="utf-8",
    )

    raw_pdf_prefix = work / f"{stem}-raw"
    lily_result = run(
        [
            "lilypond",
            "--pdf",
            "-dno-point-and-click",
            "-o",
            str(raw_pdf_prefix),
            str(clean_ly),
        ],
        check=False,
    )
    lily_warnings = diagnostics(lily_result.stdout) + diagnostics(lily_result.stderr)
    if lily_result.returncode != 0:
        lily_warnings.append(f"lilypond exited {lily_result.returncode}")

    raw_pdf = work / f"{stem}-raw.pdf"
    if not raw_pdf.exists():
        raise RuntimeError(
            f"lilypond produced no PDF for {abc_path}; "
            f"stdout:\n{lily_result.stdout}\nstderr:\n{lily_result.stderr}"
        )

    # LilyPond/Ghostscript write a random document /ID, so normalise the
    # uncompressed PDF, replace the ID with a fixed value, then recompress.
    qdf_path = work / f"{stem}-normalise.qdf"
    fixed_qdf = work / f"{stem}-normalise-fixed.qdf"
    qpdf_qdf_result = run(
        ["qpdf", "--qdf", "--object-streams=disable", str(raw_pdf), str(qdf_path)]
    )
    qdf_bytes = re.sub(
        rb"/ID \[<[0-9A-Fa-f]+>\s*<[0-9A-Fa-f]+>\]",
        b"/ID [<00000000000000000000000000000000>"
        b"<00000000000000000000000000000000>]",
        qdf_path.read_bytes(),
    )
    fixed_qdf.write_bytes(qdf_bytes)

    pdf_path = out_dir / f"{stem}.pdf"
    qpdf_result = run(
        [
            "qpdf",
            "--object-streams=generate",
            "--deterministic-id",
            str(fixed_qdf),
            str(pdf_path),
        ]
    )
    raw_pdf.unlink(missing_ok=True)
    qdf_path.unlink(missing_ok=True)
    fixed_qdf.unlink(missing_ok=True)

    page_count = None
    try:
        page_count = int(run(["qpdf", "--show-npages", str(pdf_path)]).stdout.strip())
    except Exception:  # noqa: BLE001 - page count is informational
        pass

    commands = [
        abc_result.as_dict(),
        ly_result.as_dict(),
        lily_result.as_dict(),
        qpdf_qdf_result.as_dict(),
        qpdf_result.as_dict(),
    ]
    warnings = abc_warnings + ly_warnings + lily_warnings
    return pdf_path, commands, warnings, page_count


def lilypond_pdf_info(pdf_path: Path) -> dict:
    return file_info(pdf_path)
