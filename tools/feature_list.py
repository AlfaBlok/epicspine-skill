#!/usr/bin/env python3
"""Draw each service's feature list into its public page (agent_team E43-S7 round 2; EpicSocial's added 2026-11-08).

Each list has one source in agent_team docs/features/: epicteam.json (team/index.html, features:team markers) and
epicsocial.json (social/index.html, features:social markers); the console also shows them (/deck/all#features).
This writes a list's groups into its page between its markers: a group's features that already have
their own section on the page (`section`) are left to it, the others are listed under the group's title. Public
words only: a title or text that carries a row code, a file path or brackets is refused.
A curated list (team, agent_team E97-S63: "a lot of the copy is internal audience") shows only the features that carry
`landing: {title, text}`, the copy written for people outside the team, and a group's `landing_title` and `landing_intro` over its title and intro;
a new feature stays off the public page until someone writes its landing copy.

Usage: feature_list.py --repo agent_team=~/github/agent_team [--check]
       (--check: exit 1 when the page differs from what the list gives, and write nothing)
"""
from __future__ import annotations

import argparse
import html
import json
import re
import sys
from pathlib import Path

SITE = Path(__file__).resolve().parent.parent
LISTS = {
    "team": {"page": "team/index.html", "repo": "agent_team", "file": "docs/features/epicteam.json", "curated": True},
    "social": {"page": "social/index.html", "repo": "agent_team", "file": "docs/features/epicsocial.json", "band": "section"},
}
PRIVATE = re.compile(r"\b(E\d+-[A-Z]?\d+|EPIC-\d+|L-\d+)\b|[/;()]")


def esc(s: str) -> str:
    return html.escape(s, quote=False)


def slug(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")


def render(data: dict, band: str = "band", curated: bool = False) -> str:
    out = []
    for g in data.get("groups", []):
        items = [f for f in g.get("features", []) if not f.get("section")]
        if curated:
            items = [{"id": f.get("id"), **f["landing"]} for f in items if f.get("landing")]
            g = {**g, "title": g.get("landing_title", g.get("title")), "intro": g.get("landing_intro", g.get("intro"))}
        if not items:
            continue
        for f in items:
            for k in ("title", "text"):
                if PRIVATE.search(f.get(k, "")):
                    raise SystemExit(f"{f.get('id')}: its {k} is not public words: {f.get(k)!r}")
        gid = slug(g["id"])
        title = g["title"].rstrip(".") + "."
        lis = "\n".join(f'        <li><h3>{esc(f["title"])}</h3><p>{esc(f["text"])}</p></li>' for f in items)
        intro = f'\n        <p class="was">{esc(g["intro"])}</p>' if g.get("intro") else ""
        out.append(
            f'  <section class="{band}" id="{gid}" aria-labelledby="h-{gid}">\n'
            f'    <div class="container nice">\n'
            f'      <div class="say">\n'
            f'        <h2 id="h-{gid}">{esc(title)}</h2>{intro}\n'
            f'      </div>\n'
            f'      <ul class="nice-list">\n{lis}\n      </ul>\n'
            f'    </div>\n'
            f'  </section>'
        )
    return "\n".join(out)


def splice(text: str, name: str, block: str) -> str:
    begin, end = f"<!-- features:{name} begin (tools/feature_list.py writes this) -->", f"<!-- features:{name} end -->"
    i, j = text.find(begin), text.find(end)
    if i < 0 or j < i:
        raise SystemExit(f"{name}: the page has no features:{name} markers")
    return text[:i + len(begin)] + "\n" + block + "\n" + text[j:]


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--repo", action="append", default=[], help="name=path of a repo checkout")
    ap.add_argument("--check", action="store_true")
    a = ap.parse_args(argv)
    repos = dict(r.split("=", 1) for r in a.repo)
    differ = 0
    for name, spec in LISTS.items():
        if spec["repo"] not in repos:
            raise SystemExit(f"--repo {spec['repo']}=<checkout> is needed for {name}")
        data = json.loads((Path(repos[spec["repo"]]).expanduser() / spec["file"]).read_text(encoding="utf-8"))
        page = SITE / spec["page"]
        old = page.read_text(encoding="utf-8")
        new = splice(old, name, render(data, spec.get("band", "band"), spec.get("curated", False)))
        if new == old:
            continue
        differ += 1
        if a.check:
            print(f"{spec['page']}: differs from {spec['repo']} {spec['file']}")
        else:
            page.write_text(new, encoding="utf-8")
            print(f"{spec['page']}: written from {spec['repo']} {spec['file']}")
    return 1 if a.check and differ else 0


if __name__ == "__main__":
    sys.exit(main())
