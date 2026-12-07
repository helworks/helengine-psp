#pragma once
#include "IRuntimeCpuProfileSink.hpp"
namespace helengine::psp {
/// Trace-only PSP endpoint bridge; Core supplies actual elapsed duration and stable identity.
class PspCpuProfileSink final : public ::IRuntimeCpuProfileSink {
public:
    std::uint64_t ReadMicroseconds() override;
    void RecordStage(::RuntimeCpuProfileStage stage, std::uint64_t elapsedMicroseconds) override;
    void RecordUpdateable(::IUpdateable* item, std::int32_t index, std::uint32_t typeHash, std::uint32_t ownerSceneEntityId, std::uint64_t elapsedMicroseconds) override;
    void RegisterType(::IUpdateable* item, std::uint32_t typeHash, HeCppString typeName) override;
    void ClockFault() override;
};
}
