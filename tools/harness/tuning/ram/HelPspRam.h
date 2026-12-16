// SPDX-License-Identifier: GPL-2.0-or-later
#pragma once
#include <initializer_list>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <vector>

namespace HelPspRam {
constexpr unsigned MiB = 1024 * 1024;
constexpr unsigned MaxBytes = 128 * MiB;

/// Accept only the measured geometry presets, leaving stock selection untouched if absent.
inline unsigned Requested() {
    const char *text = std::getenv("HELWORKS_PSP_RAM");
    if (!text)
        return 0;
    for (const auto *item : {"32", "64", "76", "93", "128"}) {
        if (!std::strcmp(item, text))
            return static_cast<unsigned>(std::atoi(item)) * MiB;
    }
    std::fputs("HELWORKS_PSP_RAM expected 32, 64, 76, 93 or 128 MiB\n", stderr);
    std::exit(EXIT_FAILURE);
}

/// Check distinct backing words at each seam, plus the last word and all four aliases.
inline bool Check(unsigned char *base, unsigned bytes) {
    const unsigned offsets[] = {0, 31*MiB-4, 31*MiB, 62*MiB-4, 62*MiB, 64*MiB, 93*MiB, bytes-4};
    unsigned saved[8]{};
    for (unsigned i = 0; i < 8; ++i) {
        if (offsets[i] < bytes)
            saved[i] = *reinterpret_cast<volatile unsigned *>(base + offsets[i]);
    }
    for (unsigned i = 0; i < 8; ++i) {
        if (offsets[i] < bytes)
            *reinterpret_cast<volatile unsigned *>(base + offsets[i]) = 0xA61D0200u + i;
    }
    bool ok = true;
    for (unsigned i = 0; i < 8; ++i) {
        if (offsets[i] >= bytes)
            continue;
        for (unsigned alias = 0; alias < 4; ++alias) {
            if (*reinterpret_cast<volatile unsigned *>(base + (alias << 30) + offsets[i]) != 0xA61D0200u + i)
                ok = false;
        }
    }
    for (unsigned i = 0; i < 8; ++i) {
        if (offsets[i] < bytes)
            *reinterpret_cast<volatile unsigned *>(base + offsets[i]) = saved[i];
    }
    return ok;
}
/// Before loading the guest, validate one word per physical page through each mirror.
/// Read in reverse order to expose aliasing and restore original contents before reporting.
inline unsigned CheckPages(unsigned char *base, unsigned bytes) {
    const unsigned pages = bytes / 4096;
    std::vector<unsigned> saved(pages);
    for (unsigned i = 0; i < pages; ++i) {
        saved[i] = *reinterpret_cast<volatile unsigned *>(base + i * 4096);
    }
    for (unsigned i = 0; i < pages; ++i) {
        *reinterpret_cast<volatile unsigned *>(base + i * 4096) = 0x91A10317u ^ (i * 0x9E3779B1u);
    }
    unsigned hash = 2166136261u;
    bool ok = true;
    for (unsigned alias = 0; alias < 4; ++alias) {
        auto *mirror = base + (alias << 30);
        for (unsigned i = pages; i-- > 0;) {
            const unsigned word = *reinterpret_cast<volatile unsigned *>(mirror + i * 4096);
            ok &= word == (0x91A10317u ^ (i * 0x9E3779B1u));
            hash = (hash ^ word) * 16777619u;
        }
    }
    for (unsigned i = 0; i < pages; ++i) {
        *reinterpret_cast<volatile unsigned *>(base + i * 4096) = saved[i];
    }
    if (!ok) {
        std::fputs("HELWORKS_PSP_RAM page mismatch\n", stderr);
        std::exit(EXIT_FAILURE);
    }
    return hash;
}
}  // namespace HelPspRam
