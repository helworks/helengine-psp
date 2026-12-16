#pragma once
#include <atomic>
#include <cstdint>
#include <cstdio>
#include <cstdlib>

namespace helworks_psp_media {
inline unsigned factor(const char *s) {
    if (!s) return 1;
    if (s[0] >= '1' && s[0] <= '9' && !s[1]) return s[0] - '0';
    if (s[0] == '1' && s[1] >= '0' && s[1] <= '6' && !s[2]) return 10 + s[1] - '0';
    std::fprintf(stderr, "HELWORKS_PSP_MEDIA invalid multiplier, using 1\n");
    return 1;
}

struct Profile {
    unsigned umdRead, umdSeek, msRead, msWrite, umdCapacity, msCapacity;
    bool observeRead, observeWrite, observeSeek, observeUmdRead;
};

inline const Profile &profile() {
    static const Profile config {
        factor(std::getenv("HELWORKS_PSP_UMD_READ")),
        factor(std::getenv("HELWORKS_PSP_UMD_SEEK")),
        factor(std::getenv("HELWORKS_PSP_MS_READ")),
        factor(std::getenv("HELWORKS_PSP_MS_WRITE")),
        factor(std::getenv("HELWORKS_PSP_UMD_CAPACITY")),
        factor(std::getenv("HELWORKS_PSP_MS_CAPACITY")),
        std::getenv("HELWORKS_PSP_MS_READ") != nullptr,
        std::getenv("HELWORKS_PSP_MS_WRITE") != nullptr,
        std::getenv("HELWORKS_PSP_UMD_SEEK") != nullptr,
        std::getenv("HELWORKS_PSP_UMD_READ") != nullptr
    };
    return config;
}

inline int delay(int base, unsigned rate) {
    return base > 0 ? 1 + (base - 1) / int(rate) : base;
}

enum class Operation { UmdRead, UmdSeek, MsRead, MsWrite, UmdOpen, MsOpen };

inline int sample(Operation op, int base, unsigned rate, bool enabled) {
    if (!enabled || base <= 0) return base;
    static const char *const names[] = {
        "umd_read", "umd_seek", "ms_read", "ms_write", "umd_open", "ms_open"
    };
    static std::atomic<unsigned long long> counts[6]{};
    const unsigned index = static_cast<unsigned>(op);
    const auto calls = counts[index].fetch_add(1, std::memory_order_relaxed) + 1;
    const int adjusted = delay(base, rate);
    if ((calls & (calls - 1)) == 0) {
        std::fprintf(stderr, "HELWORKS_PSP_MEDIA {\"operation\":\"%s\",\"calls\":%llu,"
            "\"before_us\":%d,\"after_us\":%d,\"factor\":%u}\n",
            names[index], calls, base, adjusted, rate);
        std::fflush(stderr);
    }
    return adjusted;
}

inline int seek(int base) {
    return sample(Operation::UmdSeek, base, profile().umdSeek, profile().observeSeek);
}

inline int opening(bool umd, bool card) {
    const auto &p = profile();
    if (umd) return sample(Operation::UmdOpen, 4000, p.umdSeek, p.observeSeek);
    return card ? sample(Operation::MsOpen, 10000, p.msRead, p.observeRead) : 10000;
}

inline int transfer(int base, bool umd, bool card, bool writing) {
    const auto &p = profile();
    if (umd) return writing ? base : sample(Operation::UmdRead, base, p.umdRead, p.observeUmdRead);
    if (!card) return base;
    if (writing) return sample(Operation::MsWrite, base, p.msWrite, p.observeWrite);
    return sample(Operation::MsRead, base, p.msRead, p.observeRead);
}

// The real sector size is 512 bytes. Reject unrepresentable card capacities.
inline std::uint64_t cardBytes(std::uint64_t bytes, unsigned multiple) {
    if (multiple == 1) return bytes;
    if (bytes > 0xffffffffULL * 512 / multiple) {
        std::fprintf(stderr, "HELWORKS_PSP_MEDIA card capacity exceeds 32-bit sectors\n");
        return 0;
    }
    return bytes * multiple;
}

inline std::uint64_t cardSize(std::uint64_t bytes) {
    return cardBytes(bytes, profile().msCapacity);
}

inline bool fits(std::uint64_t imageBytes, unsigned multiple) {
    return multiple == 1 || imageBytes <= (std::uint64_t(multiple) << 32);
}

inline std::uint64_t isoOffset(std::uint32_t sector, std::uint32_t legacy,
                               std::uint32_t position, unsigned multiple) {
    // Preserve the stock 32-bit addition when the extension is disabled.
    if (multiple == 1) return std::uint32_t(legacy + position);
    return std::uint64_t(sector) * 2048 + position;
}
}  // namespace helworks_psp_media
