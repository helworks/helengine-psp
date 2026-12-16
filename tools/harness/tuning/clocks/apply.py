"""Install instruction and GE budgets in isolated PPSSPP Frozen r6 sources."""
from pathlib import Path
import re
import sys


def apply(root):
    """<summary>Verify all charge sites before writing the modified files.</summary>"""
    header = root / "Core/HelPspClocks.h"
    if header.exists():
        raise ValueError(f"already installed: {header}")
    hooks = {
        "Core/HLE/sceDisplay.cpp": {
            "void hleEnterVblank(u64 userdata, int cyclesLate) {":
                "void hleEnterVblank(u64 userdata, int cyclesLate) {\n"
                "\tHelPspClocks::Settings().Vblank(CoreTiming::GetTicks(currentMIPS));",
        },
        "headless/Headless.cpp": {
            "coreParameter.cpuCore = (CPUCore)cpuCore;":
                "coreParameter.cpuCore = HelPspClocks::Settings().active ? CPUCore::INTERPRETER : (CPUCore)cpuCore;",
        },
        "Core/MIPS/MIPSTables.cpp": {
            "mips->downcount -= cycleCount;": "mips->downcount -= HelPspClocks::Cpu(cycleCount);",
            "mips->downcount -= GetInstructionCycleEstimate(instr);":
                "mips->downcount -= HelPspClocks::Cpu(GetInstructionCycleEstimate(instr));",
        },
        "Core/MIPS/Interpreter.cpp": {
            "--mips->downcount;": "mips->downcount -= HelPspClocks::Cpu(1);",
        },
    }
    charges = {"GPU/GPUCommon.cpp": 6, "GPU/GPUCommonHW.cpp": 5, "GPU/Software/SoftGpu.cpp": 2}
    changes = {}
    for name in [*hooks, *charges]:
        path = root / name
        source = path.read_text(encoding="utf-8")
        if "HelPspClocks" in source or "#include " not in source:
            raise ValueError(f"unexpected source: {path}")
        for old, new in hooks.get(name, {}).items():
            if source.count(old) != 1:
                raise ValueError(f"expected exactly one {old} in {path}")
            source = source.replace(old, new)
        if name in charges:
            source, count = re.subn(r"cyclesExecuted \+= ([^;\n]+);",
                                    r"cyclesExecuted += HelPspClocks::Gpu(\1);", source)
            if count != charges[name]:
                raise ValueError(f"unexpected GE charges in {path}: {count}")
        changes[path] = source.replace("#include ", '#include "Core/HelPspClocks.h"\n#include ', 1)
    header.write_bytes(Path(__file__).with_name(header.name).read_bytes())
    for path, source in changes.items():
        path.write_bytes(source.encode("utf-8"))


if __name__ == "__main__":
    apply(Path(sys.argv[1]))
