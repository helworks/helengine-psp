"""Run with the compiled probe and a fresh absolute JSONL path in Sweet Storage."""
import os
from pathlib import Path
import subprocess
import sys

from validate import validate


def check_probe(binary, path):
    """<summary>Exercise disabled, invalid and exclusive output, then corrupt the sample.</summary>"""
    env = os.environ.copy()
    for name, status in [("", 0), ("relative", 2), (str(path), 0), (str(path), 2)]:
        env["HELWORKS_PSP_TRACE"] = name
        result = subprocess.run([binary], env=env, capture_output=True)
        if result.returncode != status:
            raise AssertionError(result.stderr)
    lines = path.read_text(encoding="ascii").splitlines(keepends=True)
    if validate(lines) != dict(commands=3, draws=2, vblanks=1):
        raise AssertionError("wrong draw totals")
    for sample in [lines, lines[:-1], lines[:-1] + ['{"event":']]:
        if validate(sample, partial=True) != dict(commands=2, draws=1, vblanks=1):
            raise AssertionError("counted commands after last vblank")
    for sample in [lines[:3], lines[:-1] + ['{"event":"limit"}\n'],
                   lines[:3] + [lines[3].replace('"draws":1', '"draws":0')]]:
        try:
            validate(sample, partial=True)
        except ValueError:
            continue
        raise AssertionError("accepted invalid prefix")
    for bad in [lines[:-1], lines + lines[-1:], lines[:1] + lines[2:],
                lines[:-1] + [lines[-1].replace('"draws":2', '"draws":1')]]:
        try:
            validate(bad)
        except ValueError:
            continue
        raise AssertionError("accepted corrupt trace")


if __name__ == "__main__":
    check_probe(sys.argv[1], Path(sys.argv[2]))
