"""Independently audit frozen PSP clock, display, storage and mapping telemetry."""
import json
from pathlib import Path
import sys

from run import EBOOT, HERE, HOST, PROFILES, profile_values, psp, require

sys.path.insert(0,str(HERE.parent/"trace"))
from validate import validate


def page_digest(pages):
    """Recompute the four reversed page walks with 32-bit overflow."""
    value = 2166136261
    for _ in range(4):
        for i in range(pages-1,-1,-1):
            value = (value ^ (0x91A10317 ^ (i*0x9E3779B1))) * 16777619 & 0xffffffff
    return value


def media(rows, config):
    """Validate sampled HLE waits without estimating unsampled operation counts."""
    streams = {}
    for sample in rows:
        op = sample["operation"]
        key = op.replace("_open","_read").upper()
        rate = int(config["HELWORKS_PSP_"+key])
        before = sample["before_us"]
        require(before>0 and sample["factor"]==rate and
                sample["after_us"]==(before+rate-1)//rate,"incorrect I/O delay")
        stream = streams.setdefault(op,[])
        require(sample["calls"]==1<<len(stream),"missing I/O sample")
        stream.append(sample)
    return {key:dict(samples=len(s),last_call=s[-1]["calls"],first_us=s[0]["before_us"],
                     adjusted_us=s[0]["after_us"]) for key,s in streams.items()}


def timing(lines, config, trace):
    """Validate CPU and GPU accounting at every display boundary."""
    receipts = [dict((key,int(value)) for key,value in [part.split("=") for part in line.split()[2:]])
                for line in lines if line.startswith("HELWORKS_PSP_CLOCKS vblank ")]
    with trace.open("rb") as stream:
        fields = [e for e in map(json.loads,stream) if e["event"]=="vblank"]
    require(len(fields)==len(receipts)==121,"wrong telemetry count")
    prior = dict(cpu_base=0,gpu_base=0)
    for rec, field in zip(receipts,fields,strict=True):
        require(rec["n"]==field["vblanks"] and rec["ticks"]==field["ticks"],"unmatched clock")
        for domain in ("cpu","gpu"):
            base = rec[domain+"_base"]
            factor = int(config["HELWORKS_PSP_"+domain.upper()])
            require(base>=prior[domain+"_base"] and rec[domain+"_ticks"]==base*100//factor,
                    "wrong cycle charge")
        prior = rec
    require(prior["cpu_base"]>0 and prior["gpu_base"]>0,"missing cycle activity")
    return prior, next(e["vblanks"] for e in fields if e["draws"])


def launch(path, result):
    """Match each pair of framebuffer receipts to one pinned executable and three frozen steps."""
    args = json.loads((path/"arguments.json").read_bytes())
    require(args["sha256"]==HOST and "--graphics=gles" in args["arguments"] and
            args["environment"]["DISPLAY"]==":91","wrong process")
    journal = [json.loads(line) for line in (path/"journal.jsonl").read_bytes().splitlines()]
    cold, = [r for r in journal if r["method"]=="launch"]
    start = cold["response"]["launch_start"]
    require(cold["params"]["sound"] is False and cold["params"]["display"] is False and
            cold["response"]["launch_id"]==result["generation"] and
            start["boundary"]=="pre_first_instruction" and start["controlled"] and
            start["real_time_clock"]["mode"]=="fixed","wrong launch")
    require(journal[-1]["method"]=="stop" and journal[-1]["response"]["stopped"],"missing stop")
    frames = [31,61,121]
    steps = [r["response"] for r in journal if r["method"]=="step"]
    require(len(steps)==len(frames) and [p["frame"] for p in result["points"]]==frames,"wrong steps")
    for step,frame,point in zip(steps,frames,result["points"],strict=True):
        require(step["status"]=="completed" and step["state"]=="frozen" and
                step["end_vblank"]==frame==step["start_vblank"]+step["completed"],"wrong boundary")
        images = [r["response"] for r in journal
                  if r["method"]=="screenshot" and r["response"]["frame"]==frame]
        require(len(images)==2 and all(e["width"]==480 and e["height"]==272 and
                e["rgb"]==point["pixels"]["rgb"] for e in images),"wrong internal frame")
    sample, = [r for r in journal if r["method"]=="read_memory"]
    probes = result["probes"]
    require(probes[0]["address"]==0x09fffffc and len(probes[0]["word"])==8,"wrong RAM address")
    if int(result["profile"]["HELWORKS_PSP_RAM"])>32:
        require(len(probes)==2 and probes[1]["address"]==0x0bfffffc and
                "main access out of range" in probes[1]["unavailable"] and
                "0x1800000" in probes[1]["unavailable"],"unexpected main window")
    else:
        require(len(probes)==1,"unexpected RAM probe")
    require(sample["params"]["address"]==0x017ffffc and
            sample["response"]["hex"]==result["probes"][0]["word"],"wrong guest read")


def audit(root,profile,rep):
    """Cross-check the native RAM receipt, GE command prefix and host evidence."""
    path = root/(profile+rep)
    result = json.loads((path/"trial.json").read_bytes())
    require(result["start"]==0 and result["host"]==HOST and result["disc"]==EBOOT and
            result["profile"]==profile_values(profile) and result["ranking_eligible"] is False,
            "wrong profile")
    for name in ("arguments.json","journal.jsonl","host.log","ge.jsonl","mcp.log"):
        require(psp.digest(path/name)==result["hashes"][name],"changed "+name)
    launch(path,result)
    config = result["profile"]
    logs = (path/"host.log").read_text(errors="replace").splitlines()
    ram, = [json.loads(line.split(" ",1)[1]) for line in logs if line.startswith("HELWORKS_PSP_RAM ")]
    mib = int(config["HELWORKS_PSP_RAM"])
    require(ram==dict(mib=mib,bytes=mib<<20,user_bytes=(mib-8)<<20,aliases=4,
                      pages=mib*256,digest=page_digest(mib*256)),"invalid page test")
    trace = path/"ge.jsonl"
    with trace.open(encoding="ascii") as stream:
        totals = validate(stream,partial=True)
    timing_end,first_draw = timing(logs,config,trace)
    storage = media([json.loads(line.split(" ",1)[1]) for line in logs
                     if line.startswith("HELWORKS_PSP_MEDIA ")], config)
    return dict(name=path.name,generation=result["generation"],ram=ram,clocks=timing_end,
                ge=totals,first_draw=first_draw,storage=storage,
                rgb=[p["pixels"]["rgb"] for p in result["points"]])


def review(root):
    """Preserve both cold observations for each profile, even when frame hashes differ."""
    runs = [audit(root,p,r) for p in PROFILES for r in "AB"]
    require(len({r["generation"] for r in runs})==len(runs),"reused launch")
    return dict(host=HOST,disc=EBOOT,frames=[31,61,121],runs=runs,ranking_eligible=False)


if __name__=="__main__":
    print(json.dumps(review(Path(sys.argv[1])),indent=2))
