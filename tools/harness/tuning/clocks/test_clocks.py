"""Run the compiled arithmetic probe for cold-launch settings."""
import os
import subprocess
import sys


def check_probe(binary):
    """<summary>Check strict parsing, native defaults and independent scales.</summary>"""
    clean = {k: v for k, v in os.environ.items() if k not in ("HELWORKS_PSP_CPU", "HELWORKS_PSP_GPU")}
    native = subprocess.run([binary], env=clean, capture_output=True, check=True)
    if native.stderr:
        raise AssertionError(native.stderr)
    for cpu, gpu in [("100", "100"), ("8000", "153"), ("177", "8000"), ("237", None), (None, "123")]:
        env = clean.copy()
        if cpu:
            env["HELWORKS_PSP_CPU"] = cpu
        if gpu:
            env["HELWORKS_PSP_GPU"] = gpu
        result = subprocess.run([binary], env=env, capture_output=True, text=True, check=True)
        if f"start cpu={cpu or 100} gpu={gpu or 100}\n" not in result.stderr or "end cpu_base=10000" not in result.stderr:
            raise AssertionError(result.stderr)
        stopped = subprocess.run([binary, "stop"], env=env, capture_output=True, text=True, check=True)
        expected = (f"HELWORKS_PSP_CLOCKS vblank n=2 ticks=24 cpu_base=10000 "
                    f"cpu_ticks={1000000 // int(cpu or 100)} gpu_base=600000 "
                    f"gpu_ticks={60000000 // int(gpu or 100)}\n")
        if not stopped.stderr.endswith(expected) or "CLOCKS end" in stopped.stderr:
            raise AssertionError(stopped.stderr)
    for value in ["", "0100", "99", "+100", "101 ", "8001", "10000000000000"]:
        for key in ["HELWORKS_PSP_CPU", "HELWORKS_PSP_GPU"]:
            result = subprocess.run([binary], env={**clean, key: value}, capture_output=True)
            if result.returncode != 2:
                raise AssertionError(value)


if __name__ == "__main__":
    check_probe(sys.argv[1])
