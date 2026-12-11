"""Post a message to the other PC: append it to your outbox, commit only that file, push your branch to team.

    python coord/post.py --me aatiq --topic "re-score of F1" --body "53 trip-days: 16.9 % (was 17.7 %) ..."
    python coord/post.py --me farhan --topic "F1 pushed" --body-file note.md

Refuses if you are not on your own branch. Never touches main or origin.
"""
import argparse
import datetime as dt
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import REMOTE, SIDES, git  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--me", choices=SIDES, required=True)
    ap.add_argument("--topic", required=True)
    ap.add_argument("--body", default="")
    ap.add_argument("--body-file")
    ap.add_argument("--no-push", action="store_true")
    a = ap.parse_args()
    branch, outbox, _, _ = SIDES[a.me]
    cur = git("rev-parse", "--abbrev-ref", "HEAD")
    if cur != branch:
        sys.exit(f"you are on '{cur}', expected '{branch}': git checkout {branch} first")
    body = Path(a.body_file).read_text(encoding="utf-8") if a.body_file else a.body
    ist = dt.datetime.now(dt.timezone(dt.timedelta(hours=5, minutes=30))).strftime("%d %b %H:%M IST")
    head = git("rev-parse", "--short", "HEAD")
    p = Path(git("rev-parse", "--show-toplevel")) / outbox
    with open(p, "a", encoding="utf-8") as f:
        f.write(f"\n## {ist}, {a.topic}\n(branch {branch} at {head})\n\n{body.strip()}\n")
    git("add", outbox)
    name = git("config", "user.name", check=False) or a.me.capitalize()
    git("-c", f"user.name={name}", "-c", "user.email=noreply@users.noreply.github.com",
        "commit", "-q", "-m", f"coord: {a.topic}", "--", outbox)
    if not a.no_push:
        git("push", "-q", REMOTE, branch)
    print(f"posted to {outbox} on {branch}" + ("" if a.no_push else f", pushed to {REMOTE}"))


if __name__ == "__main__":
    main()
