"""Select an explicit test RAM size before Linux PPSSPP builds its memory map."""
import argparse
from pathlib import Path

HEADER = "HelPspRam.h"
MODEL = """const unsigned helworksRamBytes = HelPspRam::Requested();
	if (helworksRamBytes)
		g_Config.iPSPModel = helworksRamBytes == Memory::RAM_NORMAL_SIZE ? PSP_MODEL_FAT : PSP_MODEL_SLIM;
	Memory::g_PSPModel = g_Config.iPSPModel;"""
MAP = """if (helworksRamBytes) {
		Memory::g_MemorySize = helworksRamBytes;
		Memory::g_UserPartitionSize = 0;
	}
	if (!Memory::Init(memMapFlags)) {"""
VERIFY = r"""if (helworksRamBytes) {
		if (PSP_GetUserPartitionEnd() != PSP_GetKernelMemoryBase() + helworksRamBytes ||
			!HelPspRam::Check(Memory::base + PSP_GetKernelMemoryBase(), helworksRamBytes)) {
			std::fputs("HELWORKS_PSP_RAM alias check failed\n", stderr);
			std::exit(EXIT_FAILURE);
		}
		std::fprintf(stderr, "HELWORKS_PSP_RAM {\"mib\":%u,\"bytes\":%u,\"user_bytes\":%u,\"aliases\":4,\"pages\":%u,\"digest\":%u}\n",
			helworksRamBytes / HelPspRam::MiB, helworksRamBytes, PSP_GetUserPartitionEnd() - PSP_GetUserMemoryBase(),
            helworksRamBytes / 4096, HelPspRam::CheckPages(Memory::base + PSP_GetKernelMemoryBase(), helworksRamBytes));
	}
	"""
HOOK = "// If it was forced on the command line. We don't want to override that."


def transform(name, text):
    """Keep PPSSPP's first two 31 MiB views and extend the final view on 64-bit Linux."""
    include = '#include "ppsspp_config.h"'
    edits = [(include, include + '\n#include "Core/HelPspRam.h"')]
    if name == "System.cpp":
        edits.extend([("Memory::g_PSPModel = g_Config.iPSPModel;", MODEL),
                      ("if (!Memory::Init(memMapFlags)) {", MAP), (HOOK, VERIFY + HOOK)])
    else:
        edits.extend([("size <= (u32)MAX_MMAP_SIZE * 3", "size <= HelPspRam::MaxBytes"),
                      ("g_MemorySize <= MAX_MMAP_SIZE * 3", "g_MemorySize <= HelPspRam::MaxBytes"),
                      ("std::min(std::max((int)g_MemorySize - MAX_MMAP_SIZE * 2, 0), MAX_MMAP_SIZE)",
                       "std::max((int)g_MemorySize - MAX_MMAP_SIZE * 2, 0)")])
    for old,new in edits:
        if text.count(old)!=1 or (new not in old and new in text):
            raise ValueError(f"unexpected PPSSPP {name} at {old}")
        text = text.replace(old,new)
    return text


def apply(root):
    """Validate the two handwritten source modules before writing to the isolated tree."""
    core = root / "Core"
    files = [core / name for name in ("System.cpp", "MemMap.cpp")]
    changes = {p:transform(p.name,p.read_text(encoding="utf8")) for p in files}
    with (core/HEADER).open("xb") as f:
        f.write(Path(__file__).with_name(HEADER).read_bytes())
    for path,text in changes.items():
        path.write_bytes(text.encode())


if __name__=="__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root",type=Path)
    apply(parser.parse_args().root)
