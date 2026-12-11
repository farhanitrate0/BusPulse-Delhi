"""Shared settings for the two-PC message channel (see coord/README.md)."""
import subprocess
import sys

REMOTE = "team"   # private repo; never origin, never main
SIDES = {
    # me: (my branch, my outbox, their branch, my inbox)
    "aatiq": ("build-phase-google-manual", "coord/TO_FARHAN.md", "farhan-upgrades", "coord/TO_AATIQ.md"),
    "farhan": ("farhan-upgrades", "coord/TO_AATIQ.md", "build-phase-google-manual", "coord/TO_FARHAN.md"),
}


def git(*args, check=True):
    r = subprocess.run(["git", *args], capture_output=True, text=True, encoding="utf-8", errors="replace")
    if check and r.returncode:
        sys.exit(f"git {' '.join(args)} failed: {r.stderr.strip()}")
    return r.stdout.strip()
