# PSPDEV include, link and library order of the PSP CMake target.
include platform.mk
CXX := psp-g++
FLAGS := -I$(PSPDEV)/psp/include -I$(PSPDEV)/psp/sdk/include -DPSP -std=gnu++20 \
    -Isrc -Isrc/generated-compat -Igenerated -pipe -g0 \
    -DHELENGINE_PSP_ENABLE_RUNTIME_STARTUP=1 -DHELENGINE_PSP_ISOLATED_BOOT=1 \
    -DHELENGINE_PSP_ENABLE_RENDER_PROFILER=1
LINK := -L$(PSPDEV)/lib -L$(PSPDEV)/psp/lib -L$(PSPDEV)/psp/sdk/lib -Wl,-zmax-page-size=128
OBJECTS := $(SOURCES:%.cpp=build/%.o)
extra := $(if $(wildcard probe.cpp),build/probe.o)
stamp = @awk '{print $$1}' /proc/uptime >> phases

.PHONY: fixed warm edit
fixed: $(OBJECTS)
	printf '%s\n' $(OBJECTS) > build/objects.txt
	tar cf /slot/fixed.tar build/objects.txt $(OBJECTS)

build/%.o: %.cpp
	mkdir -p $(@D)
	$(CXX) $(FLAGS) -Os -c $< -o $@

warm: $(extra)
	$(CXX) $(FLAGS) -O0 -MMD -MF prefix.d -x c++-header prefix.hpp -o prefix.hpp.gch
	! grep -E '(generated|game)/(HarnessSceneComponent|HarnessState)\.(cpp|hpp)' prefix.d
	mksfoex -d MEMSIZE=1 -s APP_VER=01.00 'Demo Disc' PARAM.SFO

edit:
	@: > phases
	$(stamp)
	$(CXX) $(FLAGS) -O0 -Werror=invalid-pch -include prefix.hpp -c gameplay.cpp -o gameplay.o
	$(stamp)
	$(CXX) $(LINK) $(OBJECTS) gameplay.o $(extra) $(LIBS) -o helengine_psp.elf
	psp-fixup-imports helengine_psp.elf
	$(stamp)
	pack-pbp EBOOT.PBP PARAM.SFO NULL NULL NULL NULL NULL helengine_psp.elf NULL
	$(stamp)
