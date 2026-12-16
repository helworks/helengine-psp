"""Check a closed GE stream in constant memory."""
import argparse
import json


def validate(lines, partial=False):
    """<summary>Recount commands, draw requests and vblanks to shutdown or the last flushed vblank.</summary>"""
    prefix = None
    truncated = False
    started = ended = False
    totals = dict(commands=0, draws=0, vblanks=0)
    for line_number, line in enumerate(lines, 1):
        if truncated:
            raise ValueError("nonfinal partial record")
        if partial and not ended and not line.endswith("\n"):
            truncated = True
            continue
        record = json.loads(line)
        event = record["event"]
        if ended or not line.endswith("\n"):
            raise ValueError(f"trailing or partial record at line {line_number}")
        if not started:
            if record != {"event": "start", "schema": "helworks.psp.ge.v1"}:
                raise ValueError("expected GE v1 header")
            started = True
            continue
        if any(type(value) is not int or value < 0 for key, value in record.items() if key != "event"):
            raise ValueError(f"invalid integer at line {line_number}")
        if event in ("command", "vblank") and "ticks" not in record:
            raise ValueError("missing ticks")
        if event == "command":
            totals["commands"] += 1
            if (record["n"] != totals["commands"] or record["pc"] >= 2**32 or
                    record["op"] >= 2**32 or "list" not in record):
                raise ValueError(f"invalid command at line {line_number}")
            totals["draws"] += 4 <= record["op"] >> 24 <= 6
        elif event in ("vblank", "end"):
            ended = event == "end"
            totals["vblanks"] += int(not ended)
            if any(record[key] != count for key, count in totals.items()):
                raise ValueError(f"total mismatch at line {line_number}")
            if not ended:
                prefix = totals.copy()
        else:
            raise ValueError(f"unexpected event {event}")
    if partial:
        if not prefix or not prefix["commands"]:
            raise ValueError("missing vblank with GE activity")
        return prefix
    if not ended or not totals["commands"] or not totals["vblanks"]:
        raise ValueError("incomplete trace or no GE/display activity")
    return totals


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("path")
    parser.add_argument("--partial", action="store_true", help="only report the last verified vblank")
    args = parser.parse_args()
    with open(args.path, encoding="ascii") as stream:
        print(json.dumps(validate(stream, partial=args.partial)))
