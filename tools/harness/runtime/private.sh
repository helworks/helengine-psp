#!/usr/bin/env bash
# Called only inside run.sh's isolated mount and network namespaces.
set -euo pipefail
umask 077
test "$(id -u)" = 0
test "$(readlink /proc/self/ns/mnt)" != "$(readlink /proc/1/ns/mnt)"
test "$(readlink /proc/self/ns/net)" != "$(readlink /proc/1/ns/net)"
test "$(dirname "$HOME")" = "$HELWORKS_SWEET_TEMP"
ip link set lo up
mount -t tmpfs -o size=1536m,mode=0700,nosuid,nodev tmpfs "$HOME"
mkdir -m 700 "$TMPDIR" "$HOME/bin" "$HOME/config" "$HOME/data" "$HOME/cache" "$HOME/run" "$HOME/emu"
mount --bind "$TMPDIR" /tmp
mkdir -m 1777 /tmp/.X11-unix
export XDG_CONFIG_HOME="$HOME/config" XDG_DATA_HOME="$HOME/data" XDG_CACHE_HOME="$HOME/cache"
export XDG_RUNTIME_DIR="$HOME/run" EMUCAP_EMU_HOME="$HOME/emu"
export XAUTHORITY="$HOME/xauth" DISPLAY=:91
dep=$HELWORKS_X_DEPS
loader=$dep/ld-linux-x86-64.so.2
printf '%s\n' '#!/bin/sh' 'd=$HELWORKS_X_DEPS' \
  'exec "$d/ld-linux-x86-64.so.2" --library-path "$d" "$d/xkbcomp" "$@"' >"$HOME/bin/xkbcomp"
chmod 700 "$HOME/bin/xkbcomp"
# Xvfb has an absolute xkbcomp path. Overlay only inside this private namespace.
mount -t overlay overlay -o "ro,lowerdir=$HOME/bin:/usr/bin" /usr/bin
test -x /usr/bin/xkbcomp
touch "$XAUTHORITY"
printf 'add %s MIT-MAGIC-COOKIE-1 %s\n' "$DISPLAY" "$(mcookie)" | xauth -q -f "$XAUTHORITY" source -
mkdir "$HOME/psp"
# Verify the private copies before extracting. The host executable remains the process image.
for bundle in pinned.tgz deps.tgz; do
    dd if="$HELWORKS_PSP_BASE/$bundle" of="$TMPDIR/$bundle" bs=4M status=none
done
(cd "$TMPDIR" && sha256sum --quiet -c "$HELWORKS_PSP_RUNTIME/archives.sha256")
base=$HOME/psp
tar xzf "$TMPDIR/pinned.tgz" --no-same-owner -C "$base"
d=$base/deps
tar xzf "$TMPDIR/deps.tgz" --no-same-owner -C "$d"
while read -r hash filename; do
    case "$filename" in
        *.so.*|*.so) cp "$dep/$filename" "$d/$filename"
                echo "$hash  $d/$filename" | sha256sum --quiet -c - ;;
    esac
done < "$HELWORKS_PSP_RUNTIME/display.sha256"
export EMUCAP_MCP_BIN="$base/emucap-mcp"
export EMUCAP_REPO_ROOT="$base/repo"
export EMUCAP_PPSSPP_BIN="$base/candidate-wrapper.py"
export EMUCAP_PSP_BRIDGE_BIN="$base/emucap-ppsspp-bridge"
export EMUCAP_CAPTURE_PRIVATE_DISPLAY=1 PSP_CAPTURE_ARGUMENT_LOG="$base/emulator-arguments.json"
export HELWORKS_PSP_HOST_SHA=9e695280534cc02770477923d3631bfcf9ec55c037680d9388d6607f9665c403
export SDL_AUDIO_DRIVER=dummy SDL_VIDEO_DRIVER=x11 ALSA_CONFIG_PATH=/dev/null
export GALLIUM_DRIVER=llvmpipe
if test -d /dev/snd; then
    mount -t tmpfs -o size=4k,mode=000,nodev,nosuid,noexec tmpfs /dev/snd
fi
# Keep /proc/PID/exe bound to the pinned binary instead of invoking ld.so as the host.
lib=/usr/lib/x86_64-linux-gnu
mount -t overlay overlay -o "ro,lowerdir=$d:$lib" "$lib"
cat > "$EMUCAP_PPSSPP_BIN" <<'PY'
#!/usr/bin/env python3
"""Use the PSP Timeline R6 frozen presentation path inside the isolated namespace."""
import hashlib, json, os, sys
from pathlib import Path
base = Path(__file__).resolve().parent
binary = base / "PPSSPPHeadless"
with binary.open("rb") as stream:
    digest = hashlib.file_digest(stream, "sha256").hexdigest()
env = os.environ
if digest != env["HELWORKS_PSP_HOST_SHA"] or env["DISPLAY"] != ":91" or env["EMUCAP_CAPTURE_PRIVATE_DISPLAY"] != "1":
    raise SystemExit("Unexpected PSP host or display")
args = sys.argv[1:]
if [a for a in args if a.startswith("--graphics=")] != ["--graphics=software"]:
    raise SystemExit("Unexpected renderer request")
args[args.index("--graphics=software")] = "--graphics=gles"
env.update(EMUCAP_HEADLESS_PRESENT="1", EMUCAP_HEADLESS_PRESENT_FROZEN="1",
           SDL_VIDEO_FORCE_EGL="1", LD_LIBRARY_PATH=str(base / "deps"))
keys = ["DISPLAY", "EMUCAP_HEADLESS_PRESENT", "EMUCAP_HEADLESS_PRESENT_FROZEN",
        "EMUCAP_HEADLESS_FROZEN_GATE", "SDL_VIDEO_FORCE_EGL", "LD_LIBRARY_PATH"]
record = dict(binary=str(binary), sha256=digest, arguments=args, environment={k:env.get(k) for k in keys})
Path(env["PSP_CAPTURE_ARGUMENT_LOG"]).write_text(json.dumps(record,indent=2)+"\n")
os.execv(str(binary), [str(binary), *args])
PY
chmod 700 "$EMUCAP_PPSSPP_BIN"
for exe in "$base/PPSSPPHeadless" "$EMUCAP_MCP_BIN" "$EMUCAP_PSP_BRIDGE_BIN" \
        "$d/libGLESv2.so.2" "$lib/libEGL_mesa.so.0" "$lib/dri/swrast_dri.so"; do
    /lib64/ld-linux-x86-64.so.2 --library-path "$d" --list "$exe" >/dev/null
done
echo "$HELWORKS_PSP_HOST_SHA  $base/PPSSPPHeadless" | sha256sum --quiet -c -
if [[ $1 == --check ]]; then
    python3 -B -c 'import sys; compile(open(sys.argv[1]).read(), sys.argv[1], "exec")' "$EMUCAP_PPSSPP_BIN"
    # Listing dependencies misses unresolved relocation symbols such as SDL3's Wayland calls.
    LD_LIBRARY_PATH="$d" python3 -B - <<'PY'
import ctypes
import socket
if [n for _, n in socket.if_nameindex()] != ["lo"]:
    raise SystemExit("Unexpected network interface")
for lib in ["libSDL3.so.0", "libGLESv2.so.2", "libEGL.so.1", "libGLEW.so.2.2"]:
    ctypes.CDLL(lib)
print("PSP host and libraries verified")
PY
    exit 0
fi
shift
"$loader" --library-path "$dep" "$dep/Xvfb" "$DISPLAY" -screen 0 1280x720x24 -nolisten tcp \
    -auth "$XAUTHORITY" -noreset >"$HOME/xvfb.log" 2>&1 &
xp=$!
export HELWORKS_XVFB_PID=$xp
trap 'kill "$xp" 2>/dev/null || true; wait "$xp" 2>/dev/null || true' EXIT
for ((i=0; i<200; i++)); do
    if [[ -S /tmp/.X11-unix/X91 ]]; then break; fi
    kill -0 "$xp" 2>/dev/null || { cat "$HOME/xvfb.log" >&2; exit 1; }
    sleep .05
done
[[ -S /tmp/.X11-unix/X91 ]] && kill -0 "$xp" || { cat "$HOME/xvfb.log" >&2; exit 1; }
python3 -B "$@"
