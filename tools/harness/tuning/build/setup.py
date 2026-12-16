"""Fetch read-only PPSSPP r6 inputs and compile the local Linux candidate without network access."""
import argparse
import os
from pathlib import Path
import subprocess

IMAGE = "sha256:43031fd895a2fbd55371dcf9153e888607d00feb66db6a40e74a045b7090e480"
HARNESS = Path(__file__).resolve().parents[2]
OUTPUT = HARNESS.parents[2] / "builds/helengine-psp/psp/harness/tuning/host"
ARCHIVES = {
    "source.tgz": "cd /home/helena/dev/helworks-emu/build/ppsspp-rendering-work/ppsspp && tar --format=posix --exclude=.git --exclude=build-headless --exclude=UWP --exclude=*.pfx --exclude=*.p12 --exclude=*.key --exclude=*.keystore -cf - . -C /home/helena/dev/helworks-emu/scratch/psp-pause/headless-frozen-build-20261209-r6/source .",
    "cache.tgz": "cd /home/helena/dev/helworks-emu/build/ppsspp-rendering-work/ppsspp && tar --format=posix --exclude=.git --exclude=*.pfx --exclude=*.key -cf - build-headless -C /home/helena/dev/helworks/tools/linux-native usr -C /home/helena/dev/helworks-emu/scratch/psp-pause/headless-frozen-build-20261209-r6 build-record.json",
    "deps.tgz": "cd /home/helena/dev/helworks-emu/build/ppsspp-rendering-work/ppsspp/.. && tar -cf - deps/root",
}


def fetch(lease, filename, command):
    """Stream remote archives to a fresh Sweet Storage file and propagate remote pipeline errors."""
    target = os.environ["HELWORKS_SSH_TARGET"]
    if not target or target.startswith("-") or any(c.isspace() for c in target):
        raise ValueError("invalid HELWORKS_SSH_TARGET")
    with (lease / filename).open("xb") as stream:
        subprocess.run(["ssh", "-o", "BatchMode=yes", target, f'bash -o pipefail -c "{command} | gzip -1"'],
                       stdout=stream, check=True)


def image_present():
    """Check the exact native image digest instead of relying on a mutable local tag."""
    status = subprocess.run(["docker", "image", "inspect", "--format", "{{.Id}}", IMAGE],
                            capture_output=True, text=True)
    return status.returncode == 0 and status.stdout.strip() == IMAGE


def main():
    """Use a private unprivileged container with read-only inputs and ephemeral build directories."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("lease", type=Path)
    parser.add_argument("--offline", action="store_true")
    args = parser.parse_args()
    root = args.lease.resolve(strict=True)
    if root.parent not in (Path("C:/sweet-temp"), Path("/mnt/c/sweet-temp")) or not root.name.startswith("agent-"):
        raise ValueError("expected Sweet Storage lease")
    if not args.offline:
        for filename, command in ARCHIVES.items():
            fetch(root, filename, command)
        if not image_present():
            fetch(root, "image.tgz", "docker image save " + IMAGE)
            with (root / "image.tgz").open("rb") as stream:
                subprocess.run(["docker", "image", "load"], stdin=stream, check=True)
    if not image_present() or not all((root / name).is_file() for name in ARCHIVES):
        raise ValueError("missing local image or input archives")
    OUTPUT.mkdir(parents=True, exist_ok=True)
    subprocess.run(["docker", "run", "--rm", "--pull", "never", "--network", "none",
                    "--memory=8g", "--cpus=2", "--pids-limit", "512", "--cap-drop", "ALL",
                    "--security-opt=no-new-privileges", "--read-only", "--user", "1000:1000",
                    "--tmpfs", "/tmp:rw,exec,size=1g,uid=1000,gid=1000",
                    "--tmpfs", "/home/helena:rw,exec,size=6g,uid=1000,gid=1000",
                    "-e", "HOME=/tmp", "-e", "PYTHONDONTWRITEBYTECODE=1",
                    "-v", f"{root.as_posix()}:/inputs:ro", "-v", f"{HARNESS.as_posix()}/tuning:/tuning:ro",
                    "-v", f"{OUTPUT.as_posix()}:/out:rw", IMAGE,
                    "bash", "/tuning/build/build.sh"], check=True)


if __name__ == "__main__":
    main()
