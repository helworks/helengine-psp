"""Verify compatibility with the pinned PPSSPP source without changing the checkout."""
from pathlib import Path
import sys

import apply

if __name__ == "__main__":
    for name, changes in apply.PATCHES.items():
        src = (Path(sys.argv[1]) / "Core" / name).read_bytes().decode()
        output = apply.transform(name, src)
        assert output.count(apply.INCLUDE) == 1
        assert apply.transform(name, output) == output
        for _, patch, _ in changes:
            try:
                apply.transform(name, output.replace(patch, ""))
            except ValueError:
                continue
            raise AssertionError(f"Partial transformation accepted in {name}")
    print("PPSSPP media patch OK")
