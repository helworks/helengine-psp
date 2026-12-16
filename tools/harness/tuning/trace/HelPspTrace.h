#pragma once
#include <cstdio>
#include <cstdlib>

namespace HelPspTrace {
/// <summary>Stop on capture errors so an incomplete sample cannot pass silently.</summary>
[[noreturn]] inline void Fail(const char *reason) {
	std::fprintf(stderr, "HELWORKS_PSP_TRACE %s\n", reason);
	std::_Exit(2);
}

/// <summary>Write ordered GE dispatches and display events from the emulation thread.</summary>
struct Writer {
	std::FILE *file = nullptr;
	unsigned long long commands = 0;
	unsigned long long draws = 0;
	unsigned long long vblanks = 0;
	unsigned long long bytes = 0;

	/// <summary>Require an unused absolute Linux path for each cold run.</summary>
	Writer() {
		const char *path = std::getenv("HELWORKS_PSP_TRACE");
		if (!path || !*path)
			return;
		if (*path != '/' || !(file = std::fopen(path, "wbx")))
			Fail("requires a new absolute path");
		Count(std::fprintf(file, "{\"event\":\"start\",\"schema\":\"helworks.psp.ge.v1\"}\n"));
	}

	/// <summary>Reserve room for closure within a 512 MiB log budget.</summary>
	void Count(int written) {
		if (written < 0)
			Fail("write failed");
		bytes += written;
		if (bytes > 512ULL * 1024 * 1024 - 512) {
			std::fputs("{\"event\":\"limit\"}\n", file);
			std::fflush(file);
			Fail("size limit");
		}
	}

	/// <summary>Record the raw word before execution, including PRIM, BEZIER and SPLINE.</summary>
	void Command(unsigned long long ticks, int id, unsigned pc, unsigned op) {
		if (!file)
			return;
		unsigned cmd = op >> 24;
		draws += cmd >= 4 && cmd <= 6;
		Count(std::fprintf(file, "{\"event\":\"command\",\"n\":%llu,\"ticks\":%llu,\"list\":%d,\"pc\":%u,\"op\":%u}\n",
			++commands, ticks, id, pc, op));
	}

	/// <summary>Flush cumulative counts at each vblank callback before guest wakeup.</summary>
	void Vblank(unsigned long long ticks) {
		if (!file)
			return;
		Count(std::fprintf(file, "{\"event\":\"vblank\",\"ticks\":%llu,\"vblanks\":%llu,\"commands\":%llu,\"draws\":%llu}\n",
			ticks, ++vblanks, commands, draws));
		if (std::fflush(file))
			Fail("flush failed");
	}

	/// <summary>Mark a complete stream only on normal process shutdown.</summary>
	~Writer() {
		if (file && (std::fprintf(file, "{\"event\":\"end\",\"vblanks\":%llu,\"commands\":%llu,\"draws\":%llu}\n",
			vblanks, commands, draws) < 0 || std::fclose(file)))
			Fail("close failed");
	}
};

/// <summary>Share a single stream between GE and display callbacks.</summary>
inline Writer &Stream() {
	static Writer writer;
	return writer;
}
}
