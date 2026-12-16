"""Install a GE dispatch trace in isolated PPSSPP Frozen r6 sources."""
from pathlib import Path
import sys


def apply(root):
    """<summary>Disable command batching for capture only and attach display markers.</summary>"""
    header = root / "Core/HelPspTrace.h"
    if header.exists():
        raise ValueError(f"already installed: {header}")
    hooks = {
        "GPU/GPUCommon.cpp": [
            ("useFastRunLoop_ = !(", "useFastRunLoop_ = !HelPspTrace::Stream().file && !(", 1),
            ("u32 op = Memory::ReadUnchecked_U32(list.pc);",
             "u32 op = Memory::ReadUnchecked_U32(list.pc);\n"
             "\t\tHelPspTrace::Stream().Command(CoreTiming::GetTicks(currentMIPS), list.id, list.pc, op);", 1),
        ],
        "GPU/GPUCommonHW.cpp": [
            ("bool fastLoad = !debugRecording_",
             "bool fastLoad = !HelPspTrace::Stream().file && !debugRecording_", 5),
        ],
        "Core/HLE/sceDisplay.cpp": [
            ("void hleEnterVblank(u64 userdata, int cyclesLate) {",
             "void hleEnterVblank(u64 userdata, int cyclesLate) {\n"
             "\tHelPspTrace::Stream().Vblank(CoreTiming::GetTicks(currentMIPS));", 1),
        ],
    }
    changes = {}
    for name, replacements in hooks.items():
        path = root / name
        source = path.read_text(encoding="utf-8")
        if "HelPspTrace" in source or "#include " not in source:
            raise ValueError(f"unexpected source: {path}")
        for old, new, count in replacements:
            if source.count(old) != count:
                raise ValueError(f"expected {count} occurrences of {old} in {path}")
            source = source.replace(old, new)
        changes[path] = source.replace("#include ", '#include "Core/HelPspTrace.h"\n#include ', 1)
    header.write_bytes(Path(__file__).with_name(header.name).read_bytes())
    for path, source in changes.items():
        path.write_bytes(source.encode("utf-8"))


if __name__ == "__main__":
    apply(Path(sys.argv[1]))
