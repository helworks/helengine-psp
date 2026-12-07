#pragma once
#include <cstdint>
namespace helengine::psp {
/// Captures readiness without keeping a pointer to temporary generated SceneId strings.
struct PspBenchmarkReadyState {
    bool ExactScene,Transition,Pending;
    std::uint32_t LoadedCount,ActiveCameras;
    bool Ready() const { return ExactScene && !Transition && !Pending && LoadedCount==1 && ActiveCameras>0; }
};
/// Counts actual low-level scene draw submissions; the host snapshots it before the HUD.
struct PspBenchmarkWork {
    std::uint32_t Submitted=0;
    bool Overflow=false;
    void Notify() { if (Submitted==UINT32_MAX) Overflow=true; else ++Submitted; }
    void Reset() { Submitted=0; Overflow=false; }
};
inline PspBenchmarkWork& PspBenchmarkDrawWork() { static PspBenchmarkWork work; return work; }
inline bool PspBenchmarkSubmitted(bool ready,std::uint32_t sceneDraws,bool overflow) { return ready && sceneDraws>0 && !overflow; }
}
