"""Record the toolchain and input hashes used for a build."""

from __future__ import annotations

import json
import os
import platform
import subprocess
from datetime import datetime, timezone
from pathlib import Path

from .util import sha256

PACKAGES = (
    "abcm2ps",
    "abcmidi",
    "ghostscript",
    "lilypond",
    "qpdf",
    "python3",
    "make",
    "fonts-urw-base35",
    "fonts-dejavu-core",
)


def package_versions() -> dict[str, str]:
    try:
        result = subprocess.run(
            ["dpkg-query", "-W", "-f=${Package}\t${Version}\n", *PACKAGES],
            capture_output=True,
            text=True,
            check=False,
        )
    except FileNotFoundError:
        return {}

    versions: dict[str, str] = {}
    for line in result.stdout.splitlines():
        if "\t" in line:
            name, version = line.split("\t", 1)
            versions[name.strip()] = version.strip()
    return versions


def _generated_at() -> str:
    epoch = os.environ.get("SOURCE_DATE_EPOCH")
    if epoch and epoch.isdigit():
        return datetime.fromtimestamp(int(epoch), tz=timezone.utc).isoformat()
    return datetime.now(tz=timezone.utc).isoformat()


def _vendor_version() -> str:
    vendor = Path(os.environ.get("SCORESHIFT_VENDOR", "/work/vendor"))
    version_file = vendor / "abc2xml" / "VERSION"
    if version_file.exists():
        return version_file.read_text(encoding="utf-8").strip()
    return "unknown"


def collect(source_dir: Path, *, extra: dict | None = None) -> dict:
    inputs = {}
    for path in sorted(source_dir.glob("*.abc")):
        inputs[path.name] = sha256(path)

    info = {
        "schema": 1,
        "generated_at_utc": _generated_at(),
        "git_commit": os.environ.get("GIT_COMMIT", "unknown"),
        "image_id": os.environ.get("SCORESHIFT_IMAGE_ID", "unknown"),
        "source_date_epoch": os.environ.get("SOURCE_DATE_EPOCH"),
        "tz": os.environ.get("TZ"),
        "python": platform.python_version(),
        "platform": platform.platform(),
        "packages": package_versions(),
        "abc2xml_version": _vendor_version(),
        "input_count": len(inputs),
        "inputs": inputs,
    }
    if extra:
        info.update(extra)
    return info


def write(build_dir: Path, info: dict) -> Path:
    build_dir.mkdir(parents=True, exist_ok=True)
    path = build_dir / "build-info.json"
    path.write_text(json.dumps(info, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return path
