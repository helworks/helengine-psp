// SPDX-License-Identifier: GPL-2.0-or-later
#include "HelPspRam.h"
#include <cassert>
#include <sys/mman.h>
#include <unistd.h>

/// Verify Linux fixed mappings, mirrored seams and restoration of the initial contents.
int main() {
    using namespace HelPspRam;
    const unsigned bytes = Requested();
    assert(bytes >= 32*MiB && bytes <= MaxBytes);
    const int fd = memfd_create("ppsspp-ram-test", MFD_CLOEXEC);
    assert(fd >= 0 && ftruncate(fd, bytes) == 0);
    const size_t reservation = 4ULL << 30;
    auto *base = static_cast<unsigned char *>(mmap(nullptr,reservation,PROT_NONE,
        MAP_PRIVATE|MAP_ANONYMOUS,-1,0));
    assert(base != MAP_FAILED);
    for (unsigned alias = 0; alias < 4; ++alias) {
        for (unsigned part = 0; part < 3; ++part) {
            unsigned offset = part * 31 * MiB;
            if (offset >= bytes)
                continue;
            unsigned size = bytes - offset;
            if (part < 2 && size > 31 * MiB)
                size = 31 * MiB;
            auto *slot = base + (alias << 30) + offset;
            assert(mmap(slot, size, PROT_READ|PROT_WRITE, MAP_SHARED|MAP_FIXED, fd, offset)==slot);
        }
    }
    assert(Check(base, bytes));
    std::printf("Digest %u\n",CheckPages(base,bytes));
    for (unsigned i = 0; i < bytes; ++i)
        assert(base[i] == 0);
    assert(mmap(base + (1u<<30),4096,PROT_READ|PROT_WRITE,MAP_PRIVATE|MAP_ANONYMOUS|MAP_FIXED,-1,0)
           ==base+(1u<<30));
    assert(!Check(base,bytes));
    assert(munmap(base,reservation) == 0);
    close(fd);
    std::printf("RAM aliases verified for %u MiB\n",bytes/MiB);
}
