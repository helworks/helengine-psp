"""Verify PSP probe data, transfer delays and guest medians offline."""
from hashlib import sha256
import json
from pathlib import Path
from statistics import median

ROOT = Path(__file__).resolve().parents[5] / "builds/helengine-psp/psp/harness/tuning"


def digest(path):
    """Bind a result to the exact executable or disc image it measured."""
    return sha256(path.read_bytes()).hexdigest()


def check(ok, reason):
    """Fail on incomplete records even if Python optimization is enabled."""
    if not ok:
        raise ValueError(reason)


def verify(root):
    """Compare the two factors per mode, operation and independent generation."""
    host = digest(root / "host/PPSSPPHeadless")
    check(host == "68c72152c9406cfe94baf98c42fd63cd4eb14e44a0a6f073a2743ca3b536d214", "host")
    generations = set()
    for mode, filename in (("card", "EBOOT.PBP"), ("disc", "disc.iso")):
        content = digest(root / "probe" / filename)
        rows = json.loads((root / "probe" / (mode + ".json")).read_bytes())
        check(len(rows) == 4, mode)
        times = {}
        operations = {"ms_write", "ms_read"}
        if mode == "disc":
            operations.add("umd_read")
        for row in rows:
            factor, rep, generation = row["factor"], row["repetition"], row["generation"]
            check(generation and generation not in generations, "generation")
            generations.add(generation)
            check(row["content"] == content and row["host"] == host and row["mode"] == mode
                  and row["ranking_eligible"] is False and row["bytes_per_operation"] == 1048576,
                  "identity")
            check(set(row["guest_us"]) == operations == set(row["median_us"]), "scope")
            for op in operations:
                calls = [s for s in row["host_samples"] if s["operation"] == op]
                check([s["calls"] for s in calls] == [1, 2, 4, 8, 16], "host samples")
                check(all(s["factor"] == factor and s["before_us"] == 655 and
                          s["after_us"] == (655 + factor - 1) // factor for s in calls), "delay")
                values = row["guest_us"][op]
                check(len(values) == 16 and all(type(v) is int and v > 0 for v in values)
                      and row["median_us"][op] == median(values), "guest samples")
                times[rep, factor, op] = median(values)
        for rep in ("A", "B"):
            for op in sorted(operations):
                stock, fast = (times[rep, f, op] for f in (1, 16))
                check(fast < stock, "guest timing did not improve")
                print(f"{mode} {rep} {op}: {stock:g} -> {fast:g} us ({stock/fast:.2f}x)")


if __name__ == "__main__":
    verify(ROOT)
