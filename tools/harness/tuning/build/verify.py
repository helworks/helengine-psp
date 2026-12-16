"""Verify the fixed PSP build artifacts and their exact local input files."""
import hashlib
import json
from pathlib import Path

from setup import IMAGE, OUTPUT


def digest(file):
    """Compute SHA-256 without executing any native host or library."""
    with file.open("rb") as stream:
        return hashlib.file_digest(stream,"sha256").hexdigest()


def verify():
    """Reject drift in sources, the Docker image selection or the published binary."""
    manifest = json.loads((OUTPUT/"identity.json").read_bytes())
    if manifest["image"] != IMAGE or digest(OUTPUT/"PPSSPPHeadless") != manifest["binary_sha256"]:
        raise ValueError("incorrect build")
    hashes = OUTPUT/"patches.sha256"
    if digest(hashes) != manifest["tuning_inputs_sha256"]:
        raise ValueError("wrong input inventory")
    tuning = Path(__file__).resolve().parents[1]
    for entry in hashes.read_text().splitlines():
        expected, name = entry.split("  ")
        target = (tuning/name).resolve()
        if not target.is_relative_to(tuning) or digest(target) != expected:
            raise ValueError("input changed "+name)
    return manifest


if __name__=="__main__":
    print(json.dumps(verify(),indent=2))
