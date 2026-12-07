#pragma once
#include <cstddef>
#include <cstdint>
#if defined(PSP_BENCHMARK_TRACE) || defined(PSP_BENCHMARK_BASELINE)
#include "helcpp_config.hpp"
#endif

namespace helengine::psp {
// Independent of Core/SDK/GPU. Callers supply actual clock reads and ready state.
struct PspBenchmarkConfig {
    const char* Scene;
    const char* SceneGuid;
    const char* CaptureId;
    std::uint32_t WarmupFrames;
    std::uint32_t RequestedFrames;
    std::uint32_t Iteration;
    std::uint32_t FreeUserBytes;
    std::uint32_t LargestFreeBlockBytes;
};
struct PspBenchmarkEndpoints {
    std::uint64_t UpdateStart, UpdateEnd, BoundaryStart, BoundaryEnd, DrawStart, DrawEnd;
};
struct PspBenchmarkSpan {
    std::uint64_t Start, End;
    std::uint32_t Id, Parent, Kind, Code, TypeHash, Owner;
    std::int32_t Index;
};
struct PspBenchmarkMetric { std::uint64_t Elapsed = 0; std::uint32_t Calls = 0; };
struct PspBenchmarkFrame {
    std::uint64_t Id = 0, Start = 0, End = 0, PresentConfirm = 0;
    PspBenchmarkEndpoints Phases{};
    std::uint32_t VblankFirst = 0, VblankLast = 0;
};
struct PspBenchmarkNoTrace {};
struct PspBenchmarkTraceStore {
    PspBenchmarkSpan Spans[3][256]{};
    PspBenchmarkMetric Metrics[3][11]{};
    std::uint32_t Count[3]{};
};

// Language-only conditional storage: no hosted C/C++ standard-library dependency.
template<bool Detailed> struct PspBenchmarkStorage {};
template<> struct PspBenchmarkStorage<true> : PspBenchmarkTraceStore {};
inline bool PspBenchmarkTokenEqual(const char* left, const char* right) {
    if (left==nullptr || right==nullptr) return left==right;
    while (*left && *left==*right) { ++left; ++right; }
    return *left==*right;
}
// Fixed JSON line formatter used only after the window stops; never allocates or uses stdio.
class PspBenchmarkJsonLine final {
public:
    void Begin(const char* type) { Length=0; Good=true; Text("HE_PSP_BENCH_V1 {\"type\":"); Quoted(type); }
    void String(const char* key, const char* value) { Field(key); Quoted(value); }
    void Number(const char* key, std::uint64_t value) { Field(key); Unsigned(value); }
    void Time(const char* key, std::uint64_t value) { Field(key); Character('"'); Unsigned(value); Character('"'); }
    void Signed(const char* key, std::int32_t value) {
        Field(key);
        if(value<0) { Character('-'); Unsigned(static_cast<std::uint64_t>(-static_cast<std::int64_t>(value))); }
        else Unsigned(static_cast<std::uint64_t>(value));
    }
    void Clock() { Text(",\"clock\":{\"domain\":\"guest\",\"source\":\"sceKernelGetSystemTimeWide / PPSSPP CoreTiming\",\"kind\":\"wall\",\"resolution_ns\":1000}"); }
    void Null(const char* key) { Field(key); Text("null"); }
    void Boolean(const char* key, bool value) { Field(key); Text(value?"true":"false"); }
    bool Emit(bool (*line)(void*,const char*), void* context) { Character('}'); return Good && line(context,Buffer); }
private:
    void Character(char value) {
        if(Length+1>=sizeof(Buffer)) { Good=false; return; }
        Buffer[Length++]=value; Buffer[Length]='\0';
    }
    void Text(const char* value) { while(*value) Character(*value++); }
    void Quoted(const char* value) {
        Character('"');
        while(*value) {
            const auto c=static_cast<unsigned char>(*value++);
            if(c<32u || c>=127u) { Good=false; return; }
            if(c=='"' || c=='\\') Character('\\');
            Character(static_cast<char>(c));
        }
        Character('"');
    }
    void Field(const char* key) { Character(','); Quoted(key); Character(':'); }
    void Unsigned(std::uint64_t value) {
        char digits[24]; unsigned count=0;
        do { digits[count++]=static_cast<char>('0'+value%10u); value/=10u; } while(value);
        while(count) Character(digits[--count]);
    }
    char Buffer[1024]{};
    std::size_t Length=0;
    bool Good=true;
};

// Template physically omits all detailed storage from the baseline executable.
template<bool Detailed> class PspBenchmarkRecorder final {
public:
    static constexpr std::uint32_t MaxFrames = Detailed ? 3 : 30;
    static constexpr std::uint32_t MaxSpans = Detailed ? 256 : 0;
    enum Fault : std::uint32_t { Overflow=1, Clock=2, Incomplete=4, SceneChanged=8, Ordering=16, Configuration=32 };
    enum Kind : std::uint32_t { Frame=0, Update=1, Boundary=2, Draw=3, CoreStage=4, Updateable=5 };
    using EmitLine = bool (*)(void*, const char*);

    explicit PspBenchmarkRecorder(PspBenchmarkConfig config) : Config(config) {
        if (!Token(config.Scene) || !Token(config.SceneGuid) || !Token(config.CaptureId)
            || config.RequestedFrames==0 || config.RequestedFrames>MaxFrames
            || config.LargestFreeBlockBytes>config.FreeUserBytes) Fail(Configuration);
    }
    bool IsMeasuring() const { return Pending && Measured && !Finished; }
    bool IsDone() const { return Finished; }
    bool WasExported() const { return Exported; }
    bool NeedsGuardConfirmation() const { return GuardPending; }
    std::uint32_t Faults() const { return FaultMask; }
    std::uint32_t FrameCount() const { return Captured; }
    const PspBenchmarkFrame& GetFrame(std::uint32_t index) const { return Frames[index]; }
    std::uint32_t SpanCount(std::uint32_t frame) const {
        if constexpr(Detailed) return Trace.Count[frame];
        return 0;
    }
    const PspBenchmarkSpan* Spans(std::uint32_t frame) const {
        if constexpr(Detailed) return Trace.Spans[frame];
        return nullptr;
    }
    // Only the next loop entry after Finish/Sync/VBlank/Swap can confirm presentation.
    void ConfirmPresent(std::uint32_t afterPresentVcount, std::uint64_t actualReadUs) {
        if (Finished) return;
        if (Pending) { Fail(Incomplete); return; }
        if (!GuardPending) return;
        const auto progress=static_cast<std::uint32_t>(afterPresentVcount-Current.VblankFirst);
        if (progress==0u || progress>=UINT32_C(0x80000000) || actualReadUs<Current.End) { Fail(Clock); return; }
        if (Measured) { Frames[Captured-1u].VblankLast=afterPresentVcount; Frames[Captured-1u].PresentConfirm=actualReadUs; }
        else ++Warmed;
        PreviousId=Current.Id; PreviousVblankEnd=afterPresentVcount; PreviousConfirmUs=actualReadUs; HavePrevious=true;
        GuardPending=false;
        if (Captured==Config.RequestedFrames) Finished=true;
    }
    void SetUserMemory(std::uint32_t freeBytes, std::uint32_t largestBlockBytes) {
        if (Finished || Pending || GuardPending || Warmed || Captured) { Fail(Ordering); return; }
        if (!freeBytes || !largestBlockBytes || largestBlockBytes>freeBytes) { Fail(Configuration); return; }
        Config.FreeUserBytes=freeBytes; Config.LargestFreeBlockBytes=largestBlockBytes;
    }
    void Begin(std::uint64_t id, bool ready, std::uint64_t start, std::uint32_t vblank) {
        if (Finished) return;
        if (Pending || GuardPending) { Fail(Incomplete); return; }
        if (!ready) {
            if (Captured) Fail(SceneChanged);
            Warmed=0; HavePrevious=false; Skipped=true; return;
        }
        if (HavePrevious && (start<PreviousConfirmUs || static_cast<std::uint32_t>(vblank-PreviousVblankEnd)>=UINT32_C(0x80000000))) { Fail(Clock); return; }
        Skipped=false;
        if (HavePrevious && (PreviousId==UINT64_MAX || id!=PreviousId+1)) { Fail(Ordering); return; }
        Pending=true; Measured=Warmed>=Config.WarmupFrames;
        Current={}; Current.Id=id; Current.Start=start; Current.VblankFirst=vblank;
        HaveRead=false; LastSample=start;
        if (Measured) ++Attempted;
    }
    void Read(std::uint64_t actualRead) {
        if (!Pending || Finished) return;
        if (actualRead<LastSample) { Fail(Clock); return; }
        LastSample=actualRead; LastRead=actualRead; HaveRead=true;
    }
    void RecordCore(std::uint32_t stage, std::uint64_t elapsed) {
        if (!IsMeasuring()) return;
        if (stage<1 || stage>17) { Fail(Incomplete); return; }
        if constexpr(Detailed) {
            std::uint64_t start, end;
            if (!Consume(elapsed,start,end)) return;
            AddSpan(start,end,CoreStage,stage,stage<=7?2:4,0,0,-1);
        }
    }
    void RecordComponent(std::int32_t index, std::uint32_t hash, std::uint32_t owner, std::uint64_t elapsed) {
        if (!IsMeasuring()) return;
        if constexpr(Detailed) {
            std::uint64_t start,end;
            if (index<0) { Fail(Incomplete); return; }
            if (!Consume(elapsed,start,end)) return;
            AddSpan(start,end,Updateable,0,UINT32_MAX,hash,owner,index);
        }
    }
    // These aggregate durations have no reconstructible timestamp endpoints.
    void RecordNative(std::uint32_t id, std::uint64_t elapsed) {
        if (!IsMeasuring()) return;
        if constexpr(Detailed) {
            if (id<100 || id>110) return;
            auto& metric=Trace.Metrics[Captured][id-100];
            if (elapsed>UINT64_MAX-metric.Elapsed || metric.Calls==UINT32_MAX) { Fail(Overflow); return; }
            metric.Elapsed+=elapsed; ++metric.Calls;
        }
    }
    void ClockFault() { if (Pending && !Finished) Fail(Clock); }
    void CancelIncomplete() { if (!Finished) Fail(Incomplete); }
    void End(bool ready, bool submitted, std::uint64_t end, std::uint32_t vblank, PspBenchmarkEndpoints phases) {
        if (Finished) return;
        if (!Pending) {
            if (Skipped) { Skipped=false; return; }
            Fail(Incomplete); return;
        }
        if (!ready) { Fail(SceneChanged); return; }
        if (!submitted) { Fail(Incomplete); return; }
        if (end<Current.Start || end<LastSample) { Fail(Clock); return; }
        const std::uint64_t points[]={Current.Start,phases.UpdateStart,phases.UpdateEnd,phases.BoundaryStart,
            phases.BoundaryEnd,phases.DrawStart,phases.DrawEnd,end};
        for (unsigned i=1;i<8;++i) if (points[i]<points[i-1]) { Fail(Ordering); return; }
        Current.End=end; Current.Phases=phases; Current.VblankLast=vblank;
        if (!Measured) { Pending=false; GuardPending=true; return; }
        if constexpr(Detailed) {
            AddSpan(Current.Start,end,Frame,0,0,0,0,-1,1);
            AddSpan(phases.UpdateStart,phases.UpdateEnd,Update,0,1,0,0,-1,2);
            AddSpan(phases.BoundaryStart,phases.BoundaryEnd,Boundary,0,1,0,0,-1,3);
            AddSpan(phases.DrawStart,phases.DrawEnd,Draw,0,1,0,0,-1,4);
            if (Finished || !ValidateSpans()) return;
        }
        Frames[Captured++]=Current; Pending=false; GuardPending=true;
    }
    // Returns false while recording or after export. A failed capture emits no partial records.
    bool Emit(EmitLine line, void* context) {
        if (!Finished || Pending || GuardPending || Exported || line==nullptr) return false;
        Exported=true;
        PspBenchmarkJsonLine out;
        out.Begin("meta"); out.Number("version",1); out.String("platform","psp");
        out.String("vblank_guard_boundary","next_loop_entry_after_finish_sync_vblank_swap");
        out.String("mode",Detailed?"trace":"baseline"); out.String("scene",Safe(Config.Scene));
        out.String("scene_guid",Safe(Config.SceneGuid)); out.String("capture_id",Safe(Config.CaptureId));
        out.Number("iteration",Config.Iteration); out.Clock();
        out.Number("warmup_app_frames",Config.WarmupFrames); out.Number("requested_app_frames",Config.RequestedFrames);
        out.Null("physical_ram_bytes"); out.String("memory_availability","user_partition_free_only");
        if (Config.FreeUserBytes) out.Number("free_user_bytes",Config.FreeUserBytes); else out.Null("free_user_bytes");
        if (Config.LargestFreeBlockBytes) out.Number("largest_free_block_bytes",Config.LargestFreeBlockBytes); else out.Null("largest_free_block_bytes");
        out.Number("span_capacity_per_frame",MaxSpans); out.Number("frame_capacity",MaxFrames);
        out.Time("timestamp_origin_us",Captured?Frames[0].Start:0);
        if(!out.Emit(line,context)) return false;
        std::uint32_t spans=0,metrics=0;
        if(!FaultMask) for(std::uint32_t f=0;f<Captured;++f) {
            const auto& row=Frames[f];out.Begin("frame");out.Time("frame_id",row.Id);out.Number("sample",f);
            out.Time("start_us",row.Start);out.Time("end_us",row.End);
            out.Time("update_start_us",row.Phases.UpdateStart);out.Time("update_end_us",row.Phases.UpdateEnd);
            out.Time("boundary_start_us",row.Phases.BoundaryStart);out.Time("boundary_end_us",row.Phases.BoundaryEnd);
            out.Time("draw_start_us",row.Phases.DrawStart);out.Time("draw_end_us",row.Phases.DrawEnd);
            out.Number("vblank_first",row.VblankFirst);out.Number("vblank_last",row.VblankLast);out.Time("present_confirm_us",row.PresentConfirm);
            if(!out.Emit(line,context)) return false;
            if constexpr(Detailed) {
                for(std::uint32_t s=0;s<Trace.Count[f];++s) {
                    const auto& event=Trace.Spans[f][s];const char* kinds[]={"frame","update","boundary","draw","core_stage","updateable"};
                    out.Begin("span");out.Time("frame_id",row.Id);out.Number("id",event.Id);out.Number("parent_id",event.Parent);
                    out.String("kind",kinds[event.Kind]);out.Number("code",event.Code);out.Time("start_us",event.Start);out.Time("end_us",event.End);
                    out.Signed("index",event.Index);out.Number("type_hash",event.TypeHash);out.Number("owner",event.Owner);
                    if(!out.Emit(line,context)) return false;
                    ++spans;
                }
                for(unsigned m=0;m<11;++m) if(Trace.Metrics[f][m].Calls) {
                    const auto& metric=Trace.Metrics[f][m];out.Begin("metric");out.Time("frame_id",row.Id);
                    out.Number("id",100u+m);out.Time("elapsed_us",metric.Elapsed);out.Number("calls",metric.Calls);
                    if(!out.Emit(line,context)) return false;
                    ++metrics;
                }
            }
        }
        out.Begin("end");out.Boolean("complete",FaultMask==0);out.Number("faults",FaultMask);
        out.Number("frames",FaultMask?0:Captured);out.Number("spans",spans);out.Number("metrics",metrics);out.Number("attempted_frames",Attempted);
        return out.Emit(line,context);
    }
private:
    static bool Token(const char* value) {
        if (!value || !*value) return false;
        for (unsigned i=0;;++i) {
            const char c=value[i]; if(!c) return i<=80;
            if(i>=80 || !((c>='a'&&c<='z')||(c>='A'&&c<='Z')||(c>='0'&&c<='9')||c=='_'||c=='-'||c=='.')) return false;
        }
    }
    static const char* Safe(const char* token) { return Token(token)?token:"invalid"; }
    void Fail(std::uint32_t reason) { FaultMask|=reason; Finished=true; Pending=false; GuardPending=false; }
    bool Consume(std::uint64_t elapsed,std::uint64_t& start,std::uint64_t& end) {
        if (!HaveRead || elapsed>LastRead || LastRead-elapsed<Current.Start) { Fail(Clock); return false; }
        start=LastRead-elapsed;end=LastRead;HaveRead=false;return true;
    }
    void AddSpan(std::uint64_t start,std::uint64_t end,std::uint32_t kind,std::uint32_t code,
        std::uint32_t parent,std::uint32_t hash,std::uint32_t owner,std::int32_t index,std::uint32_t fixedId=0) {
        if constexpr(Detailed) {
            if (Finished) return;
            auto& count=Trace.Count[Captured];
            if(count>=256 || (fixedId==0 && count>=252)) { Fail(Overflow); return; }
            Trace.Spans[Captured][count]={start,end,fixedId?fixedId:5+count,parent,kind,code,hash,owner,index};++count;
        }
    }
    bool ValidateSpans() {
        if constexpr(Detailed) {
            auto* events=Trace.Spans[Captured];const auto count=Trace.Count[Captured];
            bool objectManagerObserved=false, renderManagerObserved=false;
            for(std::uint32_t i=0;i<count;++i) {
                auto& event=events[i];
                if(event.Kind==CoreStage && event.Code==3) objectManagerObserved=true;
                if(event.Kind==CoreStage && event.Code==9) renderManagerObserved=true;
                if(event.Parent==UINT32_MAX) {
                    const PspBenchmarkSpan* best=nullptr;
                    for(std::uint32_t p=0;p<count;++p) {
                        const auto& candidate=events[p];
                        if(candidate.Kind==CoreStage && candidate.Code==3 && candidate.Start<=event.Start && event.End<=candidate.End
                            && (!best || candidate.End-candidate.Start<best->End-best->Start)) best=&candidate;
                    }
                    if(!best) { Fail(Incomplete); return false; } event.Parent=best->Id;
                }
                if(event.End<event.Start || event.Start<Current.Start || event.End>Current.End) { Fail(Ordering);return false; }
                if(event.Parent) {
                    const PspBenchmarkSpan* parent=nullptr;
                    for(std::uint32_t p=0;p<count;++p) if(events[p].Id==event.Parent) parent=&events[p];
                    if(!parent || parent->Start>event.Start || event.End>parent->End) { Fail(Ordering);return false; }
                }
            }
            // Root timers alone cannot establish that generated runtime probes executed.
            if(!objectManagerObserved || !renderManagerObserved) { Fail(Incomplete); return false; }
        }
        return true;
    }
    PspBenchmarkConfig Config;
    PspBenchmarkFrame Frames[MaxFrames]{};
    PspBenchmarkStorage<Detailed> Trace{};
    PspBenchmarkFrame Current{};
    std::uint64_t LastRead=0,LastSample=0,PreviousId=0,PreviousConfirmUs=0;
    std::uint32_t Captured=0,Warmed=0,Attempted=0,FaultMask=0,PreviousVblankEnd=0;
    bool Pending=false,Measured=false,Finished=false,Exported=false,HaveRead=false,HavePrevious=false,Skipped=false,GuardPending=false;
};

#if defined(PSP_BENCHMARK_BASELINE) && defined(PSP_BENCHMARK_TRACE)
#error Select one benchmark mode
#endif
#if defined(PSP_BENCHMARK_BASELINE) && (defined(PSP_CPU_PROFILE) || !defined(HE_CPP_FEATURE_RUNTIME_PROFILER) || HE_CPP_FEATURE_RUNTIME_PROFILER)
#error Baseline must not contain the detailed CPU sink or generated runtime profiler feature
#endif
#if defined(PSP_BENCHMARK_TRACE) && (!defined(HE_CPP_FEATURE_RUNTIME_PROFILER) || !HE_CPP_FEATURE_RUNTIME_PROFILER)
#error Trace requires generated runtime_profiler feature enabled by official configuration
#endif
#if defined(PSP_BENCHMARK_TRACE) && !defined(PSP_CPU_PROFILE)
#error Trace requires the actual Core CPU sink
#endif
#if defined(PSP_BENCHMARK_BASELINE) || defined(PSP_BENCHMARK_TRACE)
#if !defined(PSP_BENCH_SCENE) || !defined(PSP_BENCH_SCENE_GUID) || !defined(PSP_BENCH_CAPTURE_ID)
#error Explicit scenario and capture identity are required
#endif
#if defined(PSP_BENCHMARK_TRACE)
using PspActiveBenchmark = PspBenchmarkRecorder<true>;
#else
using PspActiveBenchmark = PspBenchmarkRecorder<false>;
#endif
#ifndef PSP_BENCH_WARMUP
#define PSP_BENCH_WARMUP 2
#endif
#ifndef PSP_BENCH_FRAMES
#if defined(PSP_BENCHMARK_TRACE)
#define PSP_BENCH_FRAMES 1
#else
#define PSP_BENCH_FRAMES 3
#endif
#endif
#ifndef PSP_BENCH_ITERATION
#define PSP_BENCH_ITERATION 0
#endif
inline PspActiveBenchmark& ActivePspBenchmark() {
    // One ODR instance across native frame-loop and sink; no allocation or extra source/build rule.
    static PspActiveBenchmark recorder({PSP_BENCH_SCENE, PSP_BENCH_SCENE_GUID, PSP_BENCH_CAPTURE_ID,
        PSP_BENCH_WARMUP, PSP_BENCH_FRAMES, PSP_BENCH_ITERATION,
        0,0});
    return recorder;
}
#endif
} // namespace helengine::psp
