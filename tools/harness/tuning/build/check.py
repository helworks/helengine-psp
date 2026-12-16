"""Check the six frozen overlays and SDL3 used by the 20261209-r6 candidate."""
import hashlib
import json
from pathlib import Path


def verify():
    """Reject misplaced source overlays and drift in the external SDL prefix."""
    info = json.loads(Path("build-record.json").read_bytes())
    if info["candidate"]["sha256"] != "9e695280534cc02770477923d3631bfcf9ec55c037680d9388d6607f9665c403":
        raise ValueError("wrong r6 reference")
    files = info["sourcePins"]
    if len(files)!=6:
        raise ValueError("incomplete overlay")
    files["/home/helena/dev/helworks/tools/linux-native/usr/lib/x86_64-linux-gnu/libSDL3.so.0.4.2"] = \
        "6c68aecb2057c78c02cb694edc691a81f92bda2b186e6e8ad156d79638c19048"
    for name,expected in files.items():
        if hashlib.sha256(Path(name).read_bytes()).hexdigest()!=expected:
            raise ValueError(name)
    print("Frozen r6", "and SDL3 verified", flush=True)


if __name__=="__main__":
    verify()
