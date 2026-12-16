#include "HelPspClocks.h"
#include <cassert>
#include <climits>

/// <summary>Verify each accumulated charge, including sub-tick and large costs.</summary>
int main(int argc, char **) {
	auto &profile = HelPspClocks::Settings();
	if (!profile.active) {
		profile.Vblank(1);
		assert(HelPspClocks::Cpu(1) == 1);
		assert(HelPspClocks::Gpu(60) == 60);
		return 0;
	}
	unsigned long long cpu = 0, gpu = 0;
	for (int i = 1; i <= 10000; ++i) {
		cpu += HelPspClocks::Cpu(1);
		gpu += HelPspClocks::Gpu(60);
		assert(cpu == 100ULL * i / profile.cpu.percent);
		assert(gpu == 6000ULL * i / profile.gpu.percent);
	}
	profile.Vblank(12);
	profile.Vblank(24);
	if (argc > 1)
		std::_Exit(0);
	HelPspClocks::Gpu(INT_MAX);
	assert(profile.gpu.charged == (600000ULL + INT_MAX) * 100 / profile.gpu.percent);
}
