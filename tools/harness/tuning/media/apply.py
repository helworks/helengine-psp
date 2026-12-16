"""Apply media timing and capacity settings to the frozen PPSSPP r6 tree."""
from pathlib import Path
import sys

HEADER = "HelworksPspMedia.h"
INCLUDE = '#include "Core/' + HEADER + '"'
IO = "HLE/sceIo.cpp"
MS = "HW/MemoryStick.cpp"
ISO = "FileSystems/ISOFileSystem.cpp"
CLOCK = "helworks_psp_media::"

OLD_HELPERS = """static int HelworksTransferDelay(int us, u32 handle, bool writing) {
	const auto &p = helworks_psp_media::profile();
	if (writing ? p.msWrite == 1 : (p.msRead == 1 && p.umdRead == 1))
		return us;
	IFileSystem *sys = pspFileSystem.GetHandleOwner(handle);
	if (!sys)
		return us;
	const auto flags = sys->Flags();
	return helworks_psp_media::transfer(us, !!(flags & FileSystemFlags::UMD),
		!!(flags & FileSystemFlags::CARD), writing);
}

static int HelworksOpenDelay(FileSystemFlags flags) {
	if (flags & FileSystemFlags::UMD)
		return helworks_psp_media::seek(4000);
	return helworks_psp_media::transfer(10000, false, !!(flags & FileSystemFlags::CARD), false);
}

"""
IO_HELPERS = OLD_HELPERS[:OLD_HELPERS.index("static int HelworksOpenDelay")].replace(
    "writing ? p.msWrite == 1 : (p.msRead == 1 && p.umdRead == 1)",
    "writing ? !p.observeWrite : (!p.observeRead && !p.observeUmdRead)") + """static int HelworksOpenDelay(FileSystemFlags flags) {
	return helworks_psp_media::opening(!!(flags & FileSystemFlags::UMD), !!(flags & FileSystemFlags::CARD));
}

"""
READ = 'const std::string tag = "IoRead/" + IODetermineFilename(f);'
WRITE = 'const std::string tag = "IoWrite/" + IODetermineFilename(f);'
OPEN = "int __IoOpenDelayUs(const char *filename) {"
SIZE = "flags.ReportSmallMemstick ? smallMemstickSize : (u64)g_Config.iMemStickSizeGB * 1024 * 1024 * 1024"
OPEN_ISO = "int ISOFileSystem::OpenFile(std::string filename, FileAccess access, const char *devicename) {"
CAP = CLOCK + "profile().umdCapacity"

PATCHES = {
    IO: [
        (OPEN, IO_HELPERS + OPEN, 1),
        ("return pspFileSystem.FlagsFromFilename(filename) & FileSystemFlags::UMD ? 4000 : 10000;",
         "return HelworksOpenDelay(pspFileSystem.FlagsFromFilename(filename));", 1),
        ("us = sys->Flags() & FileSystemFlags::UMD ? 4000 : 10000;", "us = HelworksOpenDelay(sys->Flags());", 1),
        (READ, "us = HelworksTransferDelay(us, f->handle, false);\n\t\t\t" + READ, 1),
        (WRITE, "us = HelworksTransferDelay(us, f->handle, true);\n\t\t" + WRITE, 1),
        ('"dev seek", 100);', '"dev seek", helworks_psp_media::seek(100));', 1),
        ("usec += 15000;", "usec += helworks_psp_media::seek(15000);", 1),
        ("u64 freeSize = FAKE_FREE_SPACE;", "u64 freeSize = helworks_psp_media::cardSize(FAKE_FREE_SPACE);", 2),
    ],
    MS: [
        (SIZE + ";", """flags.ReportSmallMemstick ? smallMemstickSize :
		helworks_psp_media::cardSize((u64)g_Config.iMemStickSizeGB * 1024 * 1024 * 1024);""", 1),
    ],
    ISO: [
        ("usec = 100000;", "usec = blockDevice->IsDisc() ? helworks_psp_media::seek(100000) : 100000;", 2),
        (OPEN_ISO, OPEN_ISO + """
	if (helworks_psp_media::profile().umdCapacity != 1 &&
			!helworks_psp_media::fits(blockDevice->GetUncompressedSize(), helworks_psp_media::profile().umdCapacity))
		return SCE_KERNEL_ERROR_ERRNO_INVALID_FILE_SIZE;""", 1),
        ("positionOnIso = e.file->startingPosition + e.seekPos;",
         "positionOnIso = helworks_psp_media::isoOffset(e.file->startsector, e.file->startingPosition, e.seekPos, " + CAP + ");", 1),
        ("x.startSector = entry->startingPosition / 2048;",
         "x.startSector = " + CAP + " == 1 ? entry->startingPosition / 2048 : entry->startsector;", 2),
        ("x.startSector = e->startingPosition/2048;",
         "x.startSector = " + CAP + " == 1 ? e->startingPosition/2048 : e->startsector;", 1),
    ],
}


def transform(name, text):
    """Refuse incompatible or incomplete source and preserve original line endings."""
    newline = "\r\n" if "\r\n" in text else "\n"
    text = text.replace("\r\n", "\n")
    patched = INCLUDE in text
    if patched and name == IO:
        text = text.replace(OLD_HELPERS, IO_HELPERS)
    for before, after, count in PATCHES[name]:
        if text.count(after if patched else before) != count:
            raise ValueError(f"PPSSPP source mismatch in {name}: {before}")
        if not patched:
            text = text.replace(before, after)
    if not patched:
        text = text.replace("#include ", INCLUDE + "\n#include ", 1)
    return text.replace("\n", newline)


def apply(root):
    """Verify all replacement sites before writing the three translation units."""
    core = root / "Core"
    updates = {core / name: transform(name, (core / name).read_bytes().decode()).encode()
               for name in PATCHES}
    updates[core / HEADER] = Path(__file__).with_name(HEADER).read_bytes()
    for path, data in updates.items():
        if not path.exists() or path.read_bytes() != data:
            path.write_bytes(data)


if __name__ == "__main__":
    apply(Path(sys.argv[1]))
