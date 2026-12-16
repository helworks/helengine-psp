"""Stage a PSP homebrew application without repacking the SDK-produced EBOOT."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
from struct import unpack_from

HARNESS = Path(__file__).resolve().parents[4] / "builds/helengine-psp/psp/harness"
PAIR = HARNESS / "pair"
CONTENT = PAIR / "A/staged-content"
SCENES = {"cooked/scenes/demodiscmainmenu.hasset", "cooked/scenes/diagnostics/harness-code.hasset"}


def metadata(sfo):
    """Parse PSP PARAM.SFO keys and check the SDK's bootable Memory Stick format."""
    if len(sfo) < 20 or sfo[:4] != b"\0PSF":
        raise ValueError("Invalid PARAM.SFO signature")
    names, values, count = unpack_from("<III", sfo, 8)
    if not 20 + 16*count <= names < values < len(sfo):
        raise ValueError("Invalid SFO tables")
    fields = {}
    for index in range(count):
        key, kind, used, capacity, offset = unpack_from("<HHIII", sfo, 20 + 16*index)
        begin = names + key
        label = sfo[begin:sfo.index(0, begin, values)].decode("ascii")
        start = values + offset
        if label in fields or used > capacity or start + capacity > len(sfo):
            raise ValueError("Invalid SFO field " + label)
        raw = sfo[start:start+used]
        if kind == 0x404 and used == 4:
            fields[label] = int.from_bytes(raw, "little")
        elif kind == 0x204 and raw.endswith(b"\0"):
            fields[label] = raw.rstrip(b"\0").decode("utf8")
        else:
            raise ValueError("Unexpected SFO format for " + label)
    if fields.get("CATEGORY") != "MG" or fields.get("BOOTABLE") != 1 or not fields.get("TITLE"):
        raise ValueError("Expected a bootable PSP Memory Stick application")
    return fields


def sections(data):
    """Identify loaded ELF32 MIPS segments independently of debugging sections."""
    if len(data) < 52 or data[:7] != b"\x7fELF\x01\x01\x01":
        raise ValueError("Expected a PSP ELF")
    kind, machine, version, entry, table = unpack_from("<HHIII", data, 16)
    stride, count = unpack_from("<HH", data, 42)
    if (kind not in (2, 0xffa0) or machine != 8 or version != 1 or stride != 32
            or table < 52 or table + stride*count > len(data)):
        raise ValueError("Invalid PSP program headers")
    segments = {}
    boot = False
    for index in range(count):
        tag, pos, address, _, size, memory, flags, _ = unpack_from("<8I", data, table + index*stride)
        if tag != 1:
            continue
        if size > memory or pos + size > len(data) or address in segments:
            raise ValueError("Invalid PSP load segment")
        segments[address] = [flags, memory, sha256(memoryview(data)[pos:pos+size]).hexdigest()]
        if flags & 1 and address <= entry < address + size:
            boot = True
    if not boot:
        raise ValueError("PSP entry point outside executable segments")
    return dict(entry=entry, segments=segments)


def inspect(data):
    """Read the actual SDK metadata and unencrypted DATA.PSP payload."""
    if len(data) < 40 or data[:8] != b"\0PBP\0\0\x01\0":
        raise ValueError("Invalid EBOOT.PBP header")
    offsets = list(unpack_from("<8I", data, 8))
    if offsets != sorted(offsets) or offsets[0] != 40 or offsets[-1] != len(data):
        raise ValueError("Unexpected PBP section boundaries")
    info = metadata(data[offsets[0]:offsets[1]])
    payload = data[offsets[6]:offsets[7]]
    return dict(title=info["TITLE"], payloadOffset=offsets[6], payloadBytes=len(payload),
                payloadSha256=sha256(payload).hexdigest(), layout=sections(payload))


def files(root):
    """Enumerate a cooked tree without including symbols or diagnostic logs."""
    return {path.relative_to(root).as_posix(): path for path in (root / "cooked").rglob("*")
            if path.is_file()}


def assets(content):
    """Reject missing scenes and unexpected top-level staging entries."""
    if any(item.name != "cooked" for item in content.iterdir()):
        raise ValueError("Expected only cooked content in " + str(content))
    paths = files(content)
    if not SCENES <= paths.keys():
        raise ValueError("Incomplete Demo Disc scene pair")
    return paths


def preview(pbp, folder, *, content=CONTENT):
    """Copy staged assets and publish the original PBP last, leaving its bytes unchanged."""
    image = folder / "EBOOT.PBP"
    data = pbp.read_bytes()
    inspect(data)
    source = assets(content)
    if (folder / "cooked").exists() or (folder / "cooked").is_symlink():
        raise FileExistsError(folder / "cooked")
    same = image.resolve() == pbp.resolve()
    if image.is_symlink() or (not same and image.exists()):
        raise FileExistsError(image)
    for name, path in source.items():
        target = folder / name
        target.parent.mkdir(parents=True, exist_ok=True)
        with target.open("xb") as stream:
            stream.write(path.read_bytes())
    if not same:
        with image.open("xb") as stream:
            stream.write(data)
    return image


def verify(image, elf, *, content=CONTENT):
    """Bind the runnable package to the native executable and complete staged content."""
    data = image.read_bytes()
    report = inspect(data)
    native = elf.read_bytes()
    if sections(native) != report["layout"]:
        raise ValueError("DATA.PSP differs from native ELF load segments")
    saved = elf.parent / "DATA.PSP"
    if saved.exists() and saved.read_bytes() != data[report["payloadOffset"]:]:
        raise ValueError("DATA.PSP differs from retained SDK output")
    expected = assets(content)
    actual = files(image.parent)
    if actual.keys() != expected.keys():
        raise ValueError("Unexpected PSP asset list")
    digests = {}
    for name in sorted(expected):
        raw = actual[name].read_bytes()
        if raw != expected[name].read_bytes():
            raise ValueError("Changed PSP asset " + name)
        digests[name] = sha256(raw).hexdigest()
    return dict(platform="psp", imageSha256=sha256(data).hexdigest(), elfSha256=sha256(native).hexdigest(),
                files=len(actual), assetsSha256=sha256(json.dumps(digests, sort_keys=True).encode()).hexdigest(),
                **report)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pbp", type=Path)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--content", type=Path, default=CONTENT)
    parser.add_argument("--elf", type=Path)
    args = parser.parse_args()
    image = preview(args.pbp, args.folder, content=args.content)
    if args.elf:
        print(json.dumps(verify(image, args.elf, content=args.content)))
    else:
        print(image)
