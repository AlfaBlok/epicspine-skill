"""Newest commit time of many files with one `git log` (agent_team E72-S4: the stale check ran one git per goal,
53 processes a scan on agent_team, slow on a loaded host)."""
from __future__ import annotations

import hashlib
import json
import os
import subprocess
import threading
from pathlib import Path

SNAPSHOTS = 6  # one per line of work: worktrees of one repo stand on different commits


def _git(repo: Path, *args: str) -> str | None:
    try:
        r = subprocess.run(["git", *args], cwd=repo, capture_output=True, text=True, timeout=10)
    except (OSError, subprocess.SubprocessError):
        return None
    return r.stdout if r.returncode == 0 else None


def remembered(repo: Path, kind: str, paths: list[str], walk) -> dict[str, list]:
    """``walk(paths, rev_range)`` -> ({path: [values]}, complete), reading history only past the last commit already read
    (infra-vps E15-S26: on a 56,000-commit repo each listing cost two 8-16 s `git log` walks, over and over).
    Kept in the repo's common git dir; any doubt (no git, rewritten history, unreadable file) walks it all again."""
    out = _git(repo, "rev-parse", "--git-common-dir", "--show-prefix", "HEAD")
    lines = out.split("\n") if out else []
    if len(lines) < 3:
        return walk(paths, None)[0]
    common, prefix, head = lines[0], lines[1], lines[2]
    file = (repo / common) / f"epicspine-{kind}-{hashlib.sha1(prefix.encode()).hexdigest()[:8]}.json"
    try:
        snaps = [s for s in json.loads(file.read_text()) if isinstance(s["paths"], dict)]
    except (OSError, ValueError, KeyError, TypeError):
        snaps = []
    base = next((s for s in snaps if s["head"] == head or _git(repo, "merge-base", "--is-ancestor", s["head"], head) is not None), None)
    known = dict(base["paths"]) if base else {}
    new = [p for p in paths if p not in known]
    if base and not new and base["head"] == head:
        return {p: known[p] for p in paths}
    whole = True
    if base and base["head"] != head and known:
        found, whole = walk(list(known), f"{base['head']}..{head}")
        for p, values in found.items():
            known[p] = sorted(set(known.get(p, [])) | set(values))
    if new:
        found, complete = walk(new, None)
        whole = whole and complete
        known.update({p: sorted(found.get(p, [])) for p in new})
    if whole:
        keep = [{"head": head, "paths": known}] + [s for s in snaps if s["head"] != head and s is not base]
        tmp = file.with_suffix(f".{os.getpid()}.tmp")
        try:
            tmp.write_text(json.dumps(keep[:SNAPSHOTS]))
            os.replace(tmp, file)
        except OSError:
            pass
    return {p: known.get(p, []) for p in paths}


def last_commits(repo: Path, paths: list[str], budget: float = 10) -> dict[str, int]:
    """Committer time of each path's newest commit (`git log -1 --format=%ct -- <path>` for many paths in one process);
    a path git never saw, or one still unseen when git fails or ``budget`` seconds run out, is absent."""
    if not paths:
        return {}

    def walk(wanted: list[str], rev_range: str | None) -> tuple[dict[str, list], bool]:
        want, seen = set(wanted), {}
        try:
            proc = subprocess.Popen(["git", "-c", "core.quotePath=false", "log", "--format=\x01%ct", "--name-only", "--relative",
                                     *([rev_range] if rev_range else []), "--", *want],
                                    cwd=repo, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)
        except (OSError, subprocess.SubprocessError):  # a loaded host must not crash the scan: these files are unknown, not stale
            return {}, False
        cut = threading.Event()
        timer = threading.Timer(budget, lambda: (cut.set(), proc.kill()))
        timer.start()
        ended = False
        try:
            stamp = None
            for line in proc.stdout:
                line = line.rstrip("\n")
                if line.startswith("\x01"):
                    stamp = int(line[1:]) if line[1:].strip().isdigit() else None
                elif line in want and line not in seen and stamp is not None:
                    seen[line] = [stamp]
                    if len(seen) == len(want):
                        break
            else:
                ended = proc.wait() == 0
        finally:
            timer.cancel()
            proc.kill()
            proc.stdout.close()
            proc.wait()
        return seen, not cut.is_set() and (ended or len(seen) == len(want))

    stamps = remembered(repo, "stamps", list(paths), walk)
    return {p: max(v) for p, v in stamps.items() if v}


def days_since(repo: Path, paths: list[str], since: str) -> dict[str, set[str]]:
    """Distinct commit days (committer date, from ``since``) per path; a git failure or timeout yields none."""

    def walk(wanted: list[str], rev_range: str | None) -> tuple[dict[str, list], bool]:
        try:
            r = subprocess.run(["git", "-c", "core.quotePath=false", "log", f"--since={since}", "--format=\x01%cs", "--name-only", "--relative",
                                *([rev_range] if rev_range else []), "--", *wanted],
                               cwd=repo, capture_output=True, text=True, timeout=10 if rev_range else 40)  # the first read is kept
        except (subprocess.TimeoutExpired, OSError):
            return {}, False
        found: dict[str, set[str]] = {}
        day, names = None, set(wanted)
        for line in r.stdout.splitlines():
            if line.startswith("\x01"):
                day = line[1:].strip()
            elif line.strip() in names and day:
                found.setdefault(line.strip(), set()).add(day)
        return {p: list(d) for p, d in found.items()}, r.returncode == 0

    return {p: {d for d in days if d >= since} for p, days in remembered(repo, "days", paths, walk).items()}
