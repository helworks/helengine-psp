#include "HelworksPspMedia.h"
#include <cassert>
#include <climits>
#include <string>

int main() {
    using namespace helworks_psp_media;
    assert(factor(nullptr) == 1);
    for (const char *s : {"", "0", "01", "17", "-2", "2x", " 9"})
        assert(factor(s) == 1);

    for (unsigned rate = 1; rate <= 16; ++rate) {
        assert(factor(std::to_string(rate).c_str()) == rate);
        assert(delay(0, rate) == 0);
        assert(delay(-1, rate) == -1);
        assert(delay(1, rate) == 1);
        assert(delay(INT_MAX, rate) == int((INT_MAX + 0LL + rate - 1) / rate));
        assert(cardBytes(16ULL << 30, rate) == rate * (16ULL << 30));
        assert(fits(std::uint64_t(rate) << 32, rate));
        if (rate > 1)
            assert(!fits((std::uint64_t(rate) << 32) + 1, rate));
    }
    assert(isoOffset(2097152, 0, 11, 1) == 11);
    assert(isoOffset(2097152, 0, 11, 2) == 4294967307ULL);
    assert(isoOffset(33554431, 0, 2047, 16) == (64ULL << 30) - 1);
    assert(cardBytes((0xffffffffULL * 512 / 16) + 1, 16) == 0);
    assert(cardBytes(0xffffffffULL * 512 / 16, 16) == 0xffffffffULL * 512);

    const auto &p = profile();
    assert(transfer(100, false, false, false) == 100);
    assert(transfer(100, true, false, true) == 100);
    assert(transfer(100, true, false, false) == delay(100, p.umdRead));
    assert(transfer(100, false, true, false) == delay(100, p.msRead));
    assert(transfer(100, false, true, true) == delay(100, p.msWrite));
    assert(seek(100000) == delay(100000, p.umdSeek));
    for (int i = 0; i < 9; ++i) {
        assert(opening(true, false) == delay(4000, p.umdSeek));
        assert(opening(false, true) == delay(10000, p.msRead));
        assert(opening(false, false) == 10000);
    }
    assert(cardSize(1024) == 1024 * p.msCapacity);
    if (std::getenv("HELWORKS_PSP_MS_READ")) {
        assert(p.umdRead == 2 && p.umdSeek == 4 && p.msRead == 8 && p.msWrite == 16);
        assert(p.umdCapacity == 3 && p.msCapacity == 5);
    } else {
        assert(p.umdRead == 1 && p.umdSeek == 1 && p.msRead == 1 && p.msWrite == 1);
        assert(p.umdCapacity == 1 && p.msCapacity == 1);
    }
}
