#pragma once

#include <atomic>
#include <cstdint>
#include <string>
#if defined(PSP_BENCHMARK_BASELINE) || defined(PSP_BENCHMARK_TRACE)
#include "platform/psp/profiling/PspBenchmarkRecorder.hpp"
#endif

#include <pspkernel.h>

class Core;
class CoreInitializationOptions;
class PlatformInfo;
class RenderManager2D;
class RenderManager3D;
class IInputBackend;
class IAudioBackend;
class SceneAsset;
class SceneManager;

namespace helengine::psp {
    /// Owns the PSP native boot flow, generated-core initialization, and frame presentation loop.
    class PspBootHost {
    public:
        /// Creates the PSP boot host with no initialized graphics or engine state.
        explicit PspBootHost(const std::string& executablePath);

        /// Initializes the PSP runtime and presents frames until shutdown.
        int Run();

    private:
        /// Initializes the GU state required by the runtime renderer.
        bool InitializeGraphics();

        /// Runs the explicit PSP runtime-startup checkpoints through startup-scene materialization.
        void RunCheckpointedStartup();

        /// Resolves and records the PSP app root used for runtime content access.
        std::string ResolveAppRootPath();

        /// Builds the runtime platform metadata embedded into the PSP generated startup manifest.
        PlatformInfo* BuildRuntimePlatformInfo();

        /// Constructs generated core and PSP platform backends and initializes the runtime.
        void InitializeCore(const std::string& appRootPath);

        /// Loads the configured startup scene through the runtime scene manager so scene lifetime stays tracked from frame one.
        void LoadStartupScene();

        /// Reads one optional startup-scene override id from the packaged app root for runtime diagnostics.
        std::string TryReadStartupSceneOverrideSceneId() const;

        /// Returns the current primary loaded-scene id, or an empty string when no scene is active.
        std::string GetPrimarySceneId() const;

        /// Returns the current runtime loaded-scene count.
        int32_t GetLoadedSceneCount() const;

        /// Runs the normal generated-core update and draw loop after startup succeeds.
        void RunMainLoop();

        /// Presents a stable blank frame continuously while generated-core runtime startup is isolated.
        void RunIsolatedFrameLoop();

        /// Registers the PSP kernel exit callback so the Home button can request a clean shutdown.
        void RegisterExitCallback();

        /// Returns whether the PSP Home button requested application shutdown.
        bool IsExitRequested() const;

        /// Handles the PSP kernel exit callback and records one shutdown request on the owning host.
        static int HandleExitCallback(int argument1, int argument2, void* common);

        /// Owns the dedicated PSP callback thread that registers the Home-button exit callback.
        static int ExitCallbackThreadEntry(SceSize argumentsSize, void* arguments);

        /// Records the currently executing boot stage for trace and fatal diagnostics.
        void EnterBootStage(const char* stageName);

        /// Records successful completion of the current boot stage.
        void CompleteBootStage();

        /// Shows one fatal diagnostic message on the PSP screen and keeps the app alive for inspection.
        void ShowFatalErrorAndHalt(const std::string& message);

        /// Begins one PSP frame and clears the color and depth buffers.
        void BeginFrame();

        /// Presents the current PSP frame to the display.
        void PresentFrame();

#if defined(PSP_BENCHMARK_BASELINE) || defined(PSP_BENCHMARK_TRACE)
        /// Actual benchmark phase endpoints and scene-only submission snapshot; omitted from ordinary builds.
        PspBenchmarkEndpoints BenchmarkEndpoints{};
        std::uint32_t BenchmarkSceneDraws=0;
        bool BenchmarkSceneOverflow=false;
        bool BenchmarkReadyAfterDraw=false;
#endif
        /// Stores the aligned GU display-list buffer used for command submission.
        unsigned int* DisplayList;

        /// Stores the executable path reported by the PSP entrypoint.
        std::string ExecutablePath;

        /// Stores the currently active PSP boot stage for diagnostics.
        const char* CurrentBootStage;

        /// Stores the resolved PSP app root used by runtime startup.
        std::string AppRootPath;

        /// Stores the generated runtime core instance.
        ::Core* EngineCore;

        /// Stores the generated runtime initialization options owned by the core.
        ::CoreInitializationOptions* EngineOptions;

        /// Stores the active PSP 3D render manager.
        ::RenderManager3D* EngineRenderManager3D;

        /// Stores the active PSP 2D render manager.
        ::RenderManager2D* EngineRenderManager2D;

        /// Stores the PSP input backend used by generated core.
        ::IInputBackend* EngineInputBackend;

        /// Stores the PSP audio backend used by generated core scene audio sources.
        ::IAudioBackend* EngineAudioBackend;

        /// Stores the last observed runtime loaded-scene count written to the PSP boot log.
        int32_t LastTracedLoadedSceneCount;

        /// Stores the last observed primary loaded-scene id written to the PSP boot log.
        std::string LastTracedPrimarySceneId;

        /// Stores whether the PSP Home button requested shutdown.
        std::atomic<bool> ExitRequested;

        /// Stores the kernel callback identifier used for Home-button exit notifications.
        int ExitCallbackId;

        /// Stores the callback thread identifier that registers the Home-button exit handler.
        SceUID ExitCallbackThreadId;

    };
}
