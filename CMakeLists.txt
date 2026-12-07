cmake_minimum_required(VERSION 3.11)

project(helengine_psp LANGUAGES C CXX)

set(CMAKE_CXX_STANDARD 20)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_CXX_EXTENSIONS ON)

option(HELENGINE_PSP_ISOLATED_BOOT "Build the PSP player in isolated blank-frame boot mode." ON)
option(HELENGINE_PSP_ENABLE_RUNTIME_STARTUP "Build the PSP player with checkpointed runtime startup enabled." OFF)
option(HELENGINE_PSP_ENABLE_BOOT_TRACE "Enable PSP boot-trace file logging." OFF)
option(HELENGINE_PSP_ENABLE_RENDER_PROFILER "Enable PSP renderer timing capture and trace emission." ON)

set(HELENGINE_PSP_BENCHMARK_MODE "off" CACHE STRING "Opt-in PSP benchmark: off, baseline or trace.")
include(cmake/PspBenchmark.cmake)
helengine_psp_benchmark(HELENGINE_PSP_BENCHMARK_DEFINITIONS)

if(HELENGINE_PSP_ENABLE_RUNTIME_STARTUP)
    set(HELENGINE_PSP_REQUIRES_RUNTIME_MANIFESTS ON)
else()
    set(HELENGINE_PSP_REQUIRES_RUNTIME_MANIFESTS OFF)
endif()

if("${HELENGINE_CORE_CPP_ROOT}" STREQUAL "")
    message(FATAL_ERROR "HELENGINE_CORE_CPP_ROOT must point at the generated helengine.core C++ output folder.")
endif()

if(NOT EXISTS "${HELENGINE_CORE_CPP_ROOT}/helcpp_config.hpp")
    message(FATAL_ERROR "HELENGINE_CORE_CPP_ROOT does not contain helcpp_config.hpp. Regenerate helengine.core C++ output first.")
endif()

if(EXISTS "${HELENGINE_CORE_CPP_ROOT}/helengine_core_unity.cpp")
    set(HELENGINE_CORE_TRANSLATION_UNIT "${HELENGINE_CORE_CPP_ROOT}/helengine_core_unity.cpp")
elseif(EXISTS "${HELENGINE_CORE_CPP_ROOT}/helengine_core_amalgamated.cpp")
    set(HELENGINE_CORE_TRANSLATION_UNIT "${HELENGINE_CORE_CPP_ROOT}/helengine_core_amalgamated.cpp")
else()
    message(FATAL_ERROR "HELENGINE_CORE_CPP_ROOT does not contain helengine_core_unity.cpp or helengine_core_amalgamated.cpp. Regenerate helengine.core C++ output first.")
endif()

if(HELENGINE_PSP_REQUIRES_RUNTIME_MANIFESTS)
    if(NOT EXISTS "${HELENGINE_CORE_CPP_ROOT}/runtime/runtime_startup_manifest.cpp")
        message(FATAL_ERROR "HELENGINE_CORE_CPP_ROOT does not contain runtime/runtime_startup_manifest.cpp. Regenerate helengine.core C++ output first.")
    endif()

    if(NOT EXISTS "${HELENGINE_CORE_CPP_ROOT}/runtime/runtime_scene_catalog_manifest.cpp")
        message(FATAL_ERROR "HELENGINE_CORE_CPP_ROOT does not contain runtime/runtime_scene_catalog_manifest.cpp. Regenerate helengine.core C++ output first.")
    endif()
endif()

set(HELENGINE_PSP_SOURCES
    src/main.cpp
    src/generated-compat/ftruncate_shim.cpp
    src/platform/psp/PspBootHost.cpp
    src/platform/psp/PspAppRootPathResolver.cpp
    src/platform/psp/PspBootTrace.cpp
    src/platform/psp/PspInputBackend.cpp
    src/platform/psp/PspMemoryCardContentStreamSource.cpp
    src/platform/psp/PspNativeFileSupport.cpp
    src/platform/psp/PspPackagedAssetLoader.cpp
    src/platform/psp/PspRuntimeSceneCatalogFactory.cpp
    src/platform/psp/audio/PspAudioBackend.cpp
    src/platform/psp/rendering/PspRenderProfiler.cpp
    src/platform/psp/rendering/PspRenderManager2D.cpp
    src/platform/psp/rendering/PspRuntimeTexture.cpp
    src/platform/psp/rendering/PspNativeTexture.cpp
    src/platform/psp/rendering/PspTextureCache.cpp
    src/platform/psp/rendering/PspRuntimeMaterial.cpp
    src/platform/psp/rendering/PspRuntimeModel.cpp
    src/platform/psp/rendering/PspRenderManager3D.cpp
    "${HELENGINE_CORE_TRANSLATION_UNIT}"
)

if(HELENGINE_PSP_REQUIRES_RUNTIME_MANIFESTS)
    list(APPEND HELENGINE_PSP_SOURCES
        "${HELENGINE_CORE_CPP_ROOT}/runtime/runtime_startup_manifest.cpp"
        "${HELENGINE_CORE_CPP_ROOT}/runtime/runtime_scene_catalog_manifest.cpp"
    )
endif()

if(EXISTS "${HELENGINE_CORE_CPP_ROOT}/runtime/runtime_code_module_manifest.cpp")
    list(APPEND HELENGINE_PSP_SOURCES "${HELENGINE_CORE_CPP_ROOT}/runtime/runtime_code_module_manifest.cpp")
endif()

if(HELENGINE_PSP_BENCHMARK_MODE STREQUAL "trace")
    list(APPEND HELENGINE_PSP_SOURCES src/platform/psp/profiling/PspCpuProfileSink.cpp)
endif()
add_executable(${PROJECT_NAME} ${HELENGINE_PSP_SOURCES})
if(HELENGINE_PSP_BENCHMARK_DEFINITIONS)
    target_compile_definitions(${PROJECT_NAME} PRIVATE ${HELENGINE_PSP_BENCHMARK_DEFINITIONS})
endif()

target_compile_features(${PROJECT_NAME} PRIVATE cxx_std_20)

if(HELENGINE_PSP_ISOLATED_BOOT)
    target_compile_definitions(${PROJECT_NAME} PRIVATE HELENGINE_PSP_ISOLATED_BOOT=1)
endif()

if(HELENGINE_PSP_ENABLE_RUNTIME_STARTUP)
    target_compile_definitions(${PROJECT_NAME} PRIVATE HELENGINE_PSP_ENABLE_RUNTIME_STARTUP=1)
endif()

if(HELENGINE_PSP_ENABLE_BOOT_TRACE)
    target_compile_definitions(${PROJECT_NAME} PRIVATE HELENGINE_PSP_ENABLE_BOOT_TRACE=1)
endif()

if(HELENGINE_PSP_ENABLE_RENDER_PROFILER)
    target_compile_definitions(${PROJECT_NAME} PRIVATE HELENGINE_PSP_ENABLE_RENDER_PROFILER=1)
endif()

target_include_directories(${PROJECT_NAME} PRIVATE
    src
    src/generated-compat
    ${HELENGINE_CORE_CPP_ROOT}
)

target_link_libraries(${PROJECT_NAME} PRIVATE
    atomic
    pspdebug
    pspdisplay
    pspfpu
    pspge
    pspgu
    pspgum
    pspaudio
    pspctrl
)

# Editor-authored EBOOT title; the default keeps the previous hardcoded value.
if(NOT DEFINED HELENGINE_PSP_GAME_TITLE OR HELENGINE_PSP_GAME_TITLE STREQUAL "")
    set(HELENGINE_PSP_GAME_TITLE "Helengine PSP")
endif()

create_pbp_file(
    TARGET ${PROJECT_NAME}
    ICON_PATH NULL
    BACKGROUND_PATH NULL
    PREVIEW_PATH NULL
    TITLE "${HELENGINE_PSP_GAME_TITLE}"
    VERSION 01.00
)
