"""Watch the other PC's branch and print every new message it posts (one line per event, flushed).

    python coord/watch.py --me aatiq            # on Aatiq's PC
    python coord/watch.py --me farhan           # on Farhan's PC

Every --every seconds: git fetch team, then read the other side's outbox (your inbox) on their branch.
Prints "NEW COMMIT ..." when their branch moves and "NEW MESSAGE: <heading>" for each new '## ' heading.
Read-only: it never commits, merges or pushes. Use it as a Claude Code Monitor command, or in a terminal.
"""
import argparse
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import REMOTE, SIDES, git  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--me", choices=SIDES, required=True)
    ap.add_argument("--every", type=int, default=120)
    a = ap.parse_args()
    _, _, their_branch, inbox = SIDES[a.me]
    ref = f"{REMOTE}/{their_branch}"
    last_sha, seen = None, None
    print(f"watching {ref}:{inbox} every {a.every}s", flush=True)
    while True:
        git("fetch", "-q", REMOTE, check=False)
        sha = git("rev-parse", "-q", "--verify", ref, check=False) or None
        if sha and sha != last_sha:
            text = git("show", f"{ref}:{inbox}", check=False)
            heads = [l for l in text.splitlines() if l.startswith("## ")]
            if last_sha is not None:
                print(f"NEW COMMIT on {ref}: {sha[:7]} {git('log', '-1', '--format=%s', sha, check=False)}", flush=True)
            if seen is not None:
                for h in heads[len(seen):]:
                    print(f"NEW MESSAGE in {inbox}: {h[3:]}", flush=True)
            elif heads:
                print(f"{len(heads)} earlier message(s); latest: {heads[-1][3:]}", flush=True)
            last_sha, seen = sha, heads
        elif sha is None and last_sha is None:
            print(f"{ref} does not exist yet; waiting", flush=True)
            last_sha = ""
        time.sleep(a.every)


if __name__ == "__main__":
    main()
