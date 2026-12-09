"""Small subprocess helper with captured output and readable failures."""

from __future__ import annotations

import re
import subprocess
from dataclasses import asdict, dataclass


def _stable_output(text: str) -> str:
    """Remove wall-clock timings, which differ between otherwise identical runs."""
    lines = [
        line
        for line in text.splitlines()
        if not re.search(r"\bdone in [\d.]+ secs\b", line)
    ]
    return "\n".join(lines)


def _truncate(text: str, limit: int = 2000) -> str:
    if len(text) <= limit:
        return text
    return text[:limit] + f"\n... [{len(text) - limit} characters omitted]"


def diagnostics(text: str) -> list[str]:
    """Return warning/error lines from a tool's output."""
    found: list[str] = []
    for line in text.splitlines():
        stripped = line.strip()
        if stripped.lower().startswith(("warning", "error")):
            found.append(stripped)
    return found


@dataclass
class CommandResult:
    args: list[str]
    returncode: int
    stdout: str
    stderr: str

    def as_dict(self) -> dict:
        payload = asdict(self)
        stdout = _stable_output(self.stdout)
        stderr = _stable_output(self.stderr)
        payload["stdout"] = _truncate(stdout)
        payload["stderr"] = _truncate(stderr)
        payload["stdout_length"] = len(stdout)
        payload["stderr_length"] = len(stderr)
        return payload


class CommandError(RuntimeError):
    def __init__(self, result: CommandResult):
        self.result = result
        command = " ".join(result.args)
        super().__init__(
            f"command failed ({result.returncode}): {command}\n"
            f"stdout:\n{result.stdout}\n"
            f"stderr:\n{result.stderr}"
        )


def run(args: list[str], *, check: bool = True) -> CommandResult:
    result = subprocess.run(
        [str(arg) for arg in args],
        capture_output=True,
        text=True,
        encoding="latin-1",
        errors="replace",
        check=False,
    )
    if check and result.returncode != 0:
        raise CommandError(
            CommandResult(
                args=[str(arg) for arg in args],
                returncode=result.returncode,
                stdout=result.stdout,
                stderr=result.stderr,
            )
        )
    return CommandResult(
        args=[str(arg) for arg in args],
        returncode=result.returncode,
        stdout=result.stdout,
        stderr=result.stderr,
    )


def run_bytes(args: list[str], *, check: bool = True) -> CommandResult:
    """Run a command and preserve stdout/stderr bytes via Latin-1 round-tripping."""
    result = subprocess.run(
        [str(arg) for arg in args],
        capture_output=True,
        check=False,
    )
    decoded = CommandResult(
        args=[str(arg) for arg in args],
        returncode=result.returncode,
        stdout=result.stdout.decode("latin-1"),
        stderr=result.stderr.decode("latin-1"),
    )
    if check and result.returncode != 0:
        raise CommandError(decoded)
    return decoded
