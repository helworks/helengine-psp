#!/usr/bin/env bash
set -euo pipefail
umask 077
export LC_ALL=C TZ=UTC
src=/home/helena/dev/helworks-emu/build/ppsspp-rendering-work/ppsspp
tools=/home/helena/dev/helworks/tools/linux-native
ref=/home/helena/dev/helworks-emu/scratch/psp-pause/headless-frozen-build-20261209-r6
mkdir -p "$src" "$tools" "$ref/candidate-bin"
cd "$src"
tar -xzf /inputs/deps.tgz -C ..
dd if=/inputs/source.tgz bs=4M status=none | tar -xzf -
tar -xzf /inputs/cache.tgz build-headless build-record.json
tar -xzf /inputs/cache.tgz -C "$tools" usr
python3 -B /tuning/build/check.py
for module in ram media clocks trace; do
    python3 -B "/tuning/$module/apply.py" "$src"
done
cd /tuning
sha256sum */apply.py */*.h > /out/patches.sha256
cd "$src"
cmake -S "$src" -B "$src/build-headless" -DCMAKE_RUNTIME_OUTPUT_DIRECTORY="$ref/candidate-bin" > /out/configure.log 2>&1 || { tail -c 1800 /out/configure.log; exit 1; }
cmake --build build-headless --target PPSSPPHeadless --parallel 2 > /out/build.log 2>&1 || { tail -c 1800 /out/build.log; exit 1; }
cd "$ref/candidate-bin"
readelf -d PPSSPPHeadless > /out/dependencies.txt
cp PPSSPPHeadless /out/PPSSPPHeadless
python3 -B /tuning/build/finish.py
