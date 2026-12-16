#include "HelPspTrace.h"

/// <summary>Exercise capture before and after vblank without starting PPSSPP.</summary>
int main() {
	auto &trace = HelPspTrace::Stream();
	trace.Command(12, 0, 0x08000000, 0x04030001);
	trace.Command(12, 0, 0x08000004, 0xEA000000);
	trace.Vblank(120);
	trace.Command(140, 1, 0x08000010, 0x06000000);
}
