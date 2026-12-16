"""Publish the exact hashes of the private executable and tuning inputs."""
from pathlib import Path
import hashlib
import json


def main():
    """Check expected native instrumentation using the ELF data without executing it."""
    root = Path("/out")
    binary = (root/"PPSSPPHeadless").read_bytes()
    if binary[:5]!=b"\x7fELF\x02":
        raise ValueError("expected ELF64")
    for key in ("CPU","GPU","TRACE","RAM","UMD_READ","UMD_SEEK","MS_READ","MS_WRITE",
                "UMD_CAPACITY","MS_CAPACITY"):
        if f"HELWORKS_PSP_{key}".encode() not in binary:
            raise ValueError(f"missing {key} hook")
    info = dict(binary_sha256=hashlib.sha256(binary).hexdigest(),
                tuning_inputs_sha256=hashlib.sha256((root/"patches.sha256").read_bytes()).hexdigest(),
                commit="f70df399ab3fd58ac36aae79622f55717d137d13",
                reference_patchset="109fa6e42e438d9807d29cab2d89677c968b7bfc0f041ab7a32d950054fce403",
                reference_binary="9e695280534cc02770477923d3631bfcf9ec55c037680d9388d6607f9665c403",
                image="sha256:43031fd895a2fbd55371dcf9153e888607d00feb66db6a40e74a045b7090e480")
    (root/"identity.json").write_text(json.dumps(info,indent=2,sort_keys=True)+"\n")
    print(info["binary_sha256"])


if __name__=="__main__":
    main()
