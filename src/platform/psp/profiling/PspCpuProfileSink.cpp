#include "platform/psp/profiling/PspCpuProfileSink.hpp"
#include "platform/psp/profiling/PspBenchmarkRecorder.hpp"
#include <pspkernel.h>
namespace helengine::psp {
std::uint64_t PspCpuProfileSink::ReadMicroseconds() {
    const auto actual=static_cast<std::uint64_t>(sceKernelGetSystemTimeWide());
    ActivePspBenchmark().Read(actual);
    return actual;
}
void PspCpuProfileSink::RecordStage(::RuntimeCpuProfileStage stage, std::uint64_t elapsed) {
    ActivePspBenchmark().RecordCore(static_cast<std::uint32_t>(stage),elapsed);
}
void PspCpuProfileSink::RecordUpdateable(::IUpdateable* item, std::int32_t index, std::uint32_t typeHash, std::uint32_t owner, std::uint64_t elapsed) {
    (void)item;
    ActivePspBenchmark().RecordComponent(index,typeHash,owner,elapsed);
}
void PspCpuProfileSink::RegisterType(::IUpdateable* item, std::uint32_t typeHash, HeCppString typeName) {
    // Core already supplies its stable hash with every updateable event. No names are invented.
    // This first bounded wire contract carries hash/owner identity; readable legends are unavailable.
    (void)item; (void)typeHash; (void)typeName;
}
void PspCpuProfileSink::ClockFault() { ActivePspBenchmark().ClockFault(); }
}
