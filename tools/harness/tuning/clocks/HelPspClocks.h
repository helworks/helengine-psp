#pragma once
#include <cstdio>
#include <cstdlib>

namespace HelPspClocks {
/// <summary>Reject noncanonical or unsupported percentages before boot.</summary>
inline unsigned Percent(const char *key) {
	const char *value = std::getenv(key);
	if (!value)
		return 100;
	unsigned result = 0;
	if (*value != '0') {
		for (auto p = value; *p; ++p) {
			if (*p < '0' || *p > '9' || result > 800) {
				result = 0;
				break;
			}
			result = result * 10 + (*p - '0');
		}
	}
	if (result >= 100 && result <= 8000)
		return result;
	std::fprintf(stderr, "HELWORKS_PSP_CLOCKS invalid %s\n", key);
	std::exit(2);
}

/// <summary>Carry fractions between charges on the emulation thread.</summary>
struct Budget {
	unsigned percent;
	unsigned remainder = 0;
	unsigned long long base = 0;
	unsigned long long charged = 0;

	/// <summary>Return newly due whole ticks without rounding up short steps.</summary>
	int Debit(int cost) {
		if (cost < 0) {
			std::fprintf(stderr, "HELWORKS_PSP_CLOCKS negative cost\n");
			std::exit(2);
		}
		const auto numerator = 100ULL * cost + remainder;
		const int ticks = static_cast<int>(numerator / percent);
		remainder = numerator % percent;
		base += cost;
		charged += ticks;
		return ticks;
	}
};

/// <summary>Share independent budgets across all interpreter and GPU files.</summary>
struct Profile {
	bool active = std::getenv("HELWORKS_PSP_CPU") || std::getenv("HELWORKS_PSP_GPU");
	Budget cpu{Percent("HELWORKS_PSP_CPU")};
	Budget gpu{Percent("HELWORKS_PSP_GPU")};

	/// <summary>Count the same display callbacks as the optional GE trace.</summary>
	unsigned long long vblanks = 0;

	/// <summary>Flush a usable prefix even if the supervisor terminates the process.</summary>
	void Vblank(unsigned long long ticks) {
		if (!active)
			return;
		if (std::fprintf(stderr, "HELWORKS_PSP_CLOCKS vblank n=%llu ticks=%llu cpu_base=%llu cpu_ticks=%llu gpu_base=%llu gpu_ticks=%llu\n",
				++vblanks, ticks, cpu.base, cpu.charged, gpu.base, gpu.charged) < 0 || std::fflush(stderr))
			std::_Exit(2);
	}

	/// <summary>Report the effective profile before the first charge.</summary>
	Profile() {
		if (active)
			std::fprintf(stderr, "HELWORKS_PSP_CLOCKS start cpu=%u gpu=%u\n", cpu.percent, gpu.percent);
	}

	/// <summary>Publish charge totals on normal shutdown.</summary>
	~Profile() {
		if (active)
			std::fprintf(stderr, "HELWORKS_PSP_CLOCKS end cpu_base=%llu cpu_ticks=%llu gpu_base=%llu gpu_ticks=%llu\n",
				cpu.base, cpu.charged, gpu.base, gpu.charged);
	}
};

/// <summary>Initialize once after the environment is available.</summary>
inline Profile &Settings() {
	static Profile profile;
	return profile;
}

/// <summary>Discount interpreter instruction estimates only.</summary>
inline int Cpu(int cost) {
	auto &profile = Settings();
	return profile.active ? profile.cpu.Debit(cost) : cost;
}

/// <summary>Discount new GE work, leaving existing busy intervals intact.</summary>
inline int Gpu(int cost) {
	auto &profile = Settings();
	return profile.active ? profile.gpu.Debit(cost) : cost;
}
}
