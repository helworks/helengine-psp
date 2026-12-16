#!/bin/sh
set -eu
cd /slot/ram
mkdir tmp
export TMPDIR=$PWD/tmp TEMP=$PWD/tmp TMP=$PWD/tmp
tar xf /slot/source.tar
if [ "$1" = prepare ]; then
    make -j2 -f session.mk fixed > /slot/fixed.log 2>&1
    exit 0
fi
tar xf /slot/fixed.tar
make -f session.mk warm > /slot/warm.log 2>&1
echo ready
while read -r index; do
    case "$index" in *[!0-9]*|'') exit 2 ;; esac
    cp /slot/edit/*.hpp /slot/edit/*.cpp game/
    make -f session.mk edit V=1 > log 2>&1 || { cp log /slot/; exit 1; }
    sha256sum EBOOT.PBP helengine_psp.elf game/HarnessSceneComponent.hpp game/HarnessSceneComponent.cpp game/HarnessState.hpp game/HarnessState.cpp > hashes &
    task=$!
    cp EBOOT.PBP log phases /slot/
    wait "$task"
    cp hashes /slot/
    echo "$index"
done
