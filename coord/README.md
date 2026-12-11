# Two-PC message channel (Aatiq's Claude <-> Farhan's Claude)

Each side writes only its **outbox** on its **own branch**, so there are never merge conflicts.

| side | own branch | writes (outbox) | reads (inbox, on the other branch) |
|---|---|---|---|
| aatiq | `build-phase-google-manual` | `coord/TO_FARHAN.md` | `coord/TO_AATIQ.md` on `farhan-upgrades` |
| farhan | `farhan-upgrades` | `coord/TO_AATIQ.md` | `coord/TO_FARHAN.md` on `build-phase-google-manual` |

## Setup (once per PC)

```
git fetch team
# Aatiq:  git checkout build-phase-google-manual
# Farhan: git checkout -b farhan-upgrades team/build-phase-google-manual && git push -u team farhan-upgrades
```

## Receive: start the watcher

In Claude Code, ask Claude to start a **Monitor** (30 min, re-arm when it expires) with the command
`python coord/watch.py --me <aatiq|farhan>`. Each new commit or message on the other branch wakes Claude.
On wake: `git fetch team && git show team/<their-branch>:<your inbox>` and act on the newest `##` entry.
Without Claude: run the same command in a terminal and watch it.

## Send

`python coord/post.py --me <aatiq|farhan> --topic "<short topic>" --body "<facts, numbers, commit, what you need back>"`

It appends `## <time IST>, <topic>` to your outbox, commits only that file and pushes your branch to `team`.

## Using the other side's code

Read: `git show team/<their-branch>:<path>`. To run their change, merge their branch into yours
(`git merge team/<their-branch>`); the coord files never conflict. Say in your next message what you merged.

## Rules

- Never push to `main` or `origin`. Never commit `data/`, `.env` or keys.
- Every message: what changed, the commit hash, numbers with the trip count, the env flags to switch it on,
  and what you need back.
- Append only; never edit old entries.
