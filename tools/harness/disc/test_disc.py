"""Run positive and negative packaging checks in one caller-supplied lease."""
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

import package


def rejected(function, *args, **kwargs):
    """Require malformed or stale inputs to fail rather than silently packaging them."""
    try:
        function(*args, **kwargs)
    except ValueError:
        return
    raise AssertionError("Invalid PSP input was accepted")


def test_preview(pbp, root):
    """Use the SDK's own PBP as a known-good sample and synthetic assets as fixtures."""
    data = pbp.read_bytes()
    info = package.inspect(data)
    elf = root / "native.elf"
    elf.write_bytes(data[info["payloadOffset"]:])
    damaged = bytearray(data)
    damaged[8:12] = bytes(4)
    rejected(package.inspect, damaged)
    damaged = bytearray(data)
    damaged[info["payloadOffset"]] = 0
    rejected(package.inspect, damaged)
    content = root / "staged-content"
    content.mkdir()
    rejected(package.assets, content)
    for name in package.SCENES:
        path = content / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(name.encode())
    for same in [False, True]:
        dest = root / str(same)
        dest.mkdir()
        executable = pbp
        if same:
            executable = dest / "EBOOT.PBP"
            executable.write_bytes(data)
        image = package.preview(executable, dest, content=content)
        assert image.read_bytes() == data
        assert package.verify(image, elf, content=content)["files"] == len(package.SCENES)
        (dest / sorted(package.SCENES)[0]).write_bytes(b"corrupt")
        rejected(package.verify, image, elf, content=content)


if __name__ == "__main__":
    with TemporaryDirectory(dir=sys.argv[1]) as work:
        test_preview(Path(sys.argv[2]), Path(work))
    print("PSP package tests passed")
