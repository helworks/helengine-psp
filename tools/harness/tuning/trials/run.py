"""Collect muted, single-generation Replay trials under the PSP runtime launcher."""
import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parents[1]/"runtime"))
import pspsession as psp
from pspsession import require
from presentation import image

HOST = "68c72152c9406cfe94baf98c42fd63cd4eb14e44a0a6f073a2743ca3b536d214"
EBOOT = "da783ce7be20703fd6438d7ba805bf3a774f31743beb93da7658fa1d93e015bd"
PROFILES = dict(stock={}, cpu={"CPU":"800"}, gpu={"GPU":"800"},
                both={"CPU":"800","GPU":"800"}, ram32={"RAM":"32"}, ram76={"RAM":"76"},
                ram93={"RAM":"93"}, ram128={"RAM":"128"},
                io4={"MS_READ":"4","MS_WRITE":"4"},io16={"MS_READ":"16","MS_WRITE":"16"})


def wait_for_slot():
    """Only observe process counts, leaving other agents' emulators untouched."""
    while True:
        query = subprocess.run(["pgrep","-xc","xemu"],stdout=subprocess.PIPE,text=True)
        require(query.returncode in (0,1),"unknown emulator load")
        if int(query.stdout)<=1:
            return
        time.sleep(10)


def stage(root):
    """Replace only the private ephemeral host, keeping the original MCP and firmware."""
    psp.private_display()
    home = Path.home()
    host = home/"psp/PPSSPPHeadless"
    require(home.is_mount() and host.resolve()==host and host.stat().st_nlink==1 and
            psp.digest(host)==psp.HOST,"wrong private baseline")
    source = root/"host/PPSSPPHeadless"
    require(psp.digest(source)==HOST,"unknown tuning build")
    shutil.copyfile(source, host)
    require(psp.digest(host)==HOST,"copy mismatch")
    os.environ.update(HELWORKS_PSP_HOST_SHA=HOST,LP_NUM_THREADS="0")


def profile_values(profile):
    """Pin all controls even when several groups run in one Xvfb session."""
    controls = dict(CPU="100",GPU="100",RAM="64",UMD_READ="1",UMD_SEEK="1",
                    MS_READ="1",MS_WRITE="1",UMD_CAPACITY="1",MS_CAPACITY="1")
    controls.update(PROFILES[profile])
    return {"HELWORKS_PSP_"+key:value for key,value in controls.items()}


def memory(guest, mib):
    """Read the final word of each selected bank, recording explicit bridge range errors."""
    probes = []
    for boundary in (32,64,76,93,128):
        if boundary>mib:
            continue
        address = 0x08000000 + (boundary<<20) - 4
        try:
            data = guest.read(address,4)
        except ValueError as error:
            if "main access out of range" not in str(error) or "0x1800000" not in str(error):
                raise
            probes.append(dict(address=address,unavailable=str(error)))
            break
        probes.append(dict(address=address,word=data.hex()))
    return probes


def observe(root, profile, rep):
    """Record a fresh process, stable internal RGB hashes and the native GE trace."""
    wait_for_slot()
    name = profile+rep
    work = Path.home()/name
    trace = Path.home()/(name+".jsonl")
    disc = Path.home()/"psp/replay/output/PSP/GAME/HELENGINE/EBOOT.PBP"
    config = profile_values(profile)
    os.environ.update(config,HELWORKS_PSP_TRACE=str(trace))
    before = set(Path("/tmp").glob("emu-*"))
    start = time.monotonic()
    points = []
    with psp.cold(disc,EBOOT,work,preview=True,host_sha=HOST) as guest:
        env = Path(f"/proc/{guest.pid}/environ").read_bytes().split(b"\0")
        for key,val in {**config,"LP_NUM_THREADS":"0"}.items():
            require(f"{key}={val}".encode() in env, "missing "+key)
        guest.input([])
        for frame in (31,61,121):
            guest.step(frame-guest.frame)
            guest.status()
            pixels = image(*guest.view.rgb())
            require(image(*guest.view.rgb())==pixels,"unstable frame")
            points.append(dict(frame=frame,pixels=pixels))
            print(name,frame,pixels["rgb"][:10],round(time.monotonic()-start,2),flush=True)
        probes = memory(guest,int(config["HELWORKS_PSP_RAM"]))
    workspace, = set(Path("/tmp").glob("emu-*"))-before
    log, = workspace.rglob("ppsspp.log")
    shutil.copyfile(log,work/"host.log")
    shutil.copyfile(trace,work/"ge.jsonl")
    files = ["journal.jsonl","host.log","ge.jsonl","mcp.log","arguments.json"]
    record = dict(profile=config,host=HOST,disc=EBOOT,generation=guest.generation,
                  start=guest.first_frame,points=points,probes=probes,ranking_eligible=False,
                  hashes={n:psp.digest(work/n) for n in files})
    out = root/"trials"/name
    out.mkdir(parents=True,exist_ok=True)
    require(out.resolve()==out,"redirected destination")
    (work/"trial.json").write_bytes(psp.encode(record)+b"\n")
    for n in files+["trial.json"]:
        target = out/n
        require(not target.is_symlink() and (not target.exists() or target.stat().st_nlink==1),n)
        shutil.copyfile(work/n,target)
    print(name,"complete",flush=True)


def main():
    """Serialize all new generations and repeat each profile independently."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("profiles",choices=PROFILES,nargs="+")
    parser.add_argument("--repeat",choices=("A","B","AB"),default="AB")
    args = parser.parse_args()
    root = Path(os.environ["HELWORKS_PSP_BASE"]).parent/"tuning"
    stage(root)
    for rep in args.repeat:
        for profile in args.profiles:
            observe(root,profile,rep)


if __name__=="__main__":
    main()
