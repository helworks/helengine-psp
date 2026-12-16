"""Measure synchronous PSP media transfers inside the private harness only."""
import json
import os
from pathlib import Path
import re
import shutil
import socket
import statistics
import struct
import subprocess
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "trials"))
from run import HOST, profile_values, psp, require, stage, wait_for_slot

OPERATIONS = ["ms_write", "ms_read", "umd_read"]


def exercise(client, disc, expected, address, operations):
    """Launch muted from the first instruction and inspect only the homebrew report."""
    call = client.call
    call("bootstrap")
    args = call("launch_plan", dict(system="psp", content_path=str(disc)))["preferred_launcher"]["args"]
    require(args["system"] == "psp" and args["content_path"] == str(disc), "launch plan")
    launch = call("launch", dict(args, start_frozen=True, display=False, sound=False))
    state = call("status")
    runtime = state["runtime_instance"]
    generation = runtime["launch_id"]
    start = state["launch_start"]
    require(generation == launch["launch_id"] and runtime["start_frozen"] and state["frame"] == 0
            and state["state"] == "frozen" and start["controlled"] and start["entry_boundary_active"]
            and start["boundary"] == "pre_first_instruction" and start["real_time_clock"]["mode"] == "fixed",
            "uncontrolled launch")
    require(psp.digest(runtime["content"]) == expected and
            psp.digest(f'/proc/{runtime["emulator_pid"]}/exe') == HOST, "wrong process")
    result = call("step", dict(unit="frames", count=120, cpu="main"))
    require(result["completed"] == result["requested"] == result["end_vblank"] == 120
            and result["start_vblank"] == 0 and result["state"] == "frozen", "incomplete step")
    request = dict(memory_type="main", address=address - 0x08800000, length=52 * 4)
    read, = call("read_memory_batch", dict(ranges=[request]))["reads"]
    report = struct.unpack("<52I", bytes.fromhex(read["hex"]))
    require(report[:4] == (0x50534231, len(operations), 0, 1), f"guest failed {report[:4]}")
    samples = {op: report[4 + 16*i:20 + 16*i] for i, op in enumerate(operations)}
    require(all(min(values) > 0 for values in samples.values()), "missing guest timing")
    end = call("status")
    require(end["runtime_instance"]["launch_id"] == generation and end["state"] == "frozen"
            and end["frame"] == 120, "generation changed")
    return dict(generation=generation, guest_us=samples, median_us={k: statistics.median(v) for k,v in samples.items()})


def trial(root, mode, factor, rep):
    """Use a fresh MCP process and temporary memory stick, then close the generation."""
    wait_for_slot()
    name = f"{mode}-{factor}-{rep}"
    work = Path.home() / name
    work.mkdir()
    source = root / ("disc.iso" if mode == "disc" else "EBOOT.PBP")
    disc = work / source.name
    shutil.copyfile(source, disc)
    address = int((root / (mode + ".addr")).read_text(), 16)
    require(0x08800000 <= address <= 0x09ffff30, "report outside guest RAM")
    expected = psp.digest(source)
    operations = OPERATIONS if mode == "disc" else OPERATIONS[:2]
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    workspace = Path("/tmp") / f"emu-{port}"
    workspace.mkdir(mode=0o700)
    env = dict(os.environ, EMUCAP_PORT=str(port), EMUCAP_EMU_HOME=str(workspace),
               PSP_CAPTURE_ARGUMENT_LOG=str(work / "arguments.json"))
    env.update(profile_values("stock"))
    env.update({"HELWORKS_PSP_" + op.upper(): str(factor) for op in operations})
    with (work / "mcp.log").open("xb") as log, (work / "journal.jsonl").open("xb") as journal:
        proc = subprocess.Popen([env["EMUCAP_MCP_BIN"]], cwd=work, env=env, stdin=subprocess.PIPE,
                                stdout=subprocess.PIPE, stderr=log)
        try:
            client = psp.Client(proc, journal)
            try:
                result = exercise(client, disc, expected, address, operations)
            finally:
                if hasattr(client, "launch_id"):
                    stopped = client.call("stop", dict(launch_id=client.launch_id))
                    require(stopped["stopped"] and stopped["launch_id"] == client.launch_id, "stop")
        finally:
            proc.stdin.close()
            try:
                proc.wait(timeout=12)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait()
                raise
            finally:
                proc.stdout.close()
    logfile, = workspace.rglob("ppsspp.log")
    samples = [json.loads(s) for s in re.findall(r'HELWORKS_PSP_MEDIA (\{.*?\})', logfile.read_text(errors="replace"))]
    require(not list(workspace.rglob("HELWORKS_PROBE.BIN")), "file left on card")
    for op in operations:
        rows = [s for s in samples if s["operation"] == op]
        require({1, 2, 4, 8, 16} <= {s["calls"] for s in rows}, f"missing {op} samples {rows}")
        require(all(s["factor"] == factor and s["after_us"] == (s["before_us"] + factor - 1)//factor
                    for s in rows), f"wrong host delay for {op}")
    result.update(mode=mode, factor=factor, repetition=rep, host=HOST, content=expected,
                  bytes_per_operation=1048576, host_samples=samples, ranking_eligible=False)
    print(name, result["median_us"], flush=True)
    return result


def main():
    """Keep all runtime changes in the isolated tmpfs and export the measurement report."""
    psp.private_display()
    home = Path.home()
    require(Path(os.environ["HELWORKS_SWEET_TEMP"]) in home.parents and home.is_mount()
            and Path("/tmp").samefile(home / "tmp") and os.environ["ALSA_CONFIG_PATH"] == "/dev/null"
            and not any(Path("/dev/snd").glob("*")), "isolation")
    require(psp.digest(os.environ["EMUCAP_MCP_BIN"]) == psp.MCP
            and psp.digest(os.environ["EMUCAP_PSP_BRIDGE_BIN"]) == psp.BRIDGE, "MCP or bridge")
    base = Path(os.environ["HELWORKS_PSP_BASE"]).parent / "tuning"
    stage(base)
    root = base / "probe"
    for mode in ("card", "disc"):
        rows = [trial(root, mode, factor, rep) for rep in ("A", "B") for factor in (1, 16)]
        require(len({row["generation"] for row in rows}) == 4, "generation reuse")
        (root / (mode + ".json")).write_bytes(psp.encode(rows) + b"\n")


if __name__ == "__main__":
    main()
