#!/usr/bin/env python3
"""Import the official MuJoCo agent skills from google-deepmind/mujoco.

The MuJoCo repository ships its own skills in doc/skills/<dir>/ (mujoco-python,
mujoco-studio, ...). This script copies them into skills/<skill-name>/ at a
pinned commit and records what it did in upstream-mujoco.json.

Two link rewrites make the copies work outside the MuJoCo repository; nothing
else in the files changes:

  * links between the skills (../python/SKILL.md) point at our folder names
    (../mujoco-python/SKILL.md), because each folder is named after the
    skill's `name`, which several harnesses require;
  * links into the rest of the MuJoCo repository (../../XMLreference.rst,
    ../../../model/humanoid/humanoid.xml) become GitHub URLs at the same
    commit, since those files are not copied.

Usage:
  python3 tools/sync_mujoco_skills.py                 # latest main
  python3 tools/sync_mujoco_skills.py --ref <commit>  # a specific commit
  python3 tools/sync_mujoco_skills.py --check         # verify the copies match the record

Needs network access to api.github.com and raw.githubusercontent.com.
Stdlib only.
"""
from __future__ import annotations

import argparse
import base64
import hashlib
import json
import posixpath
import re
import shutil
import sys
import time
import urllib.request
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
SKILLS = REPO / "skills"
RECORD = REPO / "upstream-mujoco.json"
GH = "google-deepmind/mujoco"
PREFIX = "doc/skills/"
UA = {"User-Agent": "open-robotics-plugin-sync"}


def fetch(url: str, tries: int = 3) -> bytes:
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers=UA)
            with urllib.request.urlopen(req, timeout=30) as r:
                return r.read()
        except OSError:
            if i == tries - 1:
                raise
            time.sleep(2 * (i + 1))
    raise AssertionError("unreachable")


def fetch_file(sha: str, path: str) -> bytes:
    """raw.githubusercontent.com, or the contents API where raw is blocked."""
    try:
        return fetch(f"https://raw.githubusercontent.com/{GH}/{sha}/{path}", tries=1)
    except OSError:
        data = json.loads(fetch(f"https://api.github.com/repos/{GH}/contents/{path}?ref={sha}"))
        return base64.b64decode(data["content"])


def resolve_ref(ref: str) -> str:
    data = json.loads(fetch(f"https://api.github.com/repos/{GH}/commits/{ref}"))
    return data["sha"]


def list_files(sha: str) -> list[str]:
    tree = json.loads(fetch(f"https://api.github.com/repos/{GH}/git/trees/{sha}?recursive=1"))
    return sorted(t["path"] for t in tree["tree"]
                  if t["type"] == "blob" and t["path"].startswith(PREFIX)
                  and t["path"].count("/") >= 3)  # doc/skills/<dir>/<file...>


def skill_name(text: str, fallback: str) -> str:
    m = re.search(r"^name:\s*([a-z0-9-]+)\s*$", text, re.M)
    return m.group(1) if m else fallback


LINK = re.compile(r"(\]\(|^\[[^\]]+\]:\s*)([^)\s]+)", re.M)


def rewrite(text: str, src_path: str, names: dict[str, str], sha: str) -> str:
    """Rewrite relative links of upstream file `src_path` (repo-relative)."""
    src_dir = posixpath.dirname(src_path)
    own = src_path[len(PREFIX):].split("/", 1)
    own_dir, own_rel = own[0], own[1]
    depth = own_rel.count("/")  # folders between the file and its skill root

    def fix(m: re.Match) -> str:
        head, target = m.group(1), m.group(2)
        if (re.match(r"[a-z][a-z0-9+.-]*:", target) or target.startswith(("#", "/"))
                or "::" in target):
            return m.group(0)
        path, frag = (target.split("#", 1) + [""])[:2]
        if not path:
            return m.group(0)
        resolved = posixpath.normpath(posixpath.join(src_dir, path))
        if resolved.startswith(PREFIX):
            parts = resolved[len(PREFIX):].split("/", 1)
            if parts[0] == own_dir:
                return m.group(0)  # inside the same skill: unchanged
            if parts[0] in names:
                new = "../" * (depth + 1) + names[parts[0]] + ("/" + parts[1] if len(parts) > 1 else "")
                return head + new + ("#" + frag if frag else "")
        kind = "tree" if path.endswith("/") else "blob"
        url = f"https://github.com/{GH}/{kind}/{sha}/{resolved}" + ("/" if path.endswith("/") else "")
        return head + url + ("#" + frag if frag else "")

    return LINK.sub(fix, text)


def digest(folder: Path) -> str:
    h = hashlib.sha256()
    files = [p for p in folder.rglob("*")
             if p.is_file() and "__pycache__" not in p.parts and p.name != ".DS_Store"]
    # Sort by the POSIX path string: Windows compares Path objects without case,
    # which would put SKILL.md after scripts/ and change the hash.
    for f in sorted(files, key=lambda p: p.relative_to(folder).as_posix()):
        h.update(f.relative_to(folder).as_posix().encode() + b"\0" + f.read_bytes())
    return h.hexdigest()


def sync(ref: str) -> int:
    sha = resolve_ref(ref)
    files = list_files(sha)
    raw = {p: fetch_file(sha, p) for p in files}
    dirs = sorted({p[len(PREFIX):].split("/", 1)[0] for p in files})
    names = {}
    for d in dirs:
        md = raw.get(f"{PREFIX}{d}/SKILL.md")
        if md is None:
            continue
        names[d] = skill_name(md.decode("utf-8"), f"mujoco-{d}")
    clash = [n for n in names.values() if (SKILLS / n).exists() and n not in old_names()]
    if clash:
        print(f"refusing to overwrite skills not created by this script: {clash}", file=sys.stderr)
        return 2
    for n in old_names():  # remove the previous import, then write the new one
        shutil.rmtree(SKILLS / n, ignore_errors=True)
    record = {"repository": f"https://github.com/{GH}", "commit": sha,
              "source": PREFIX, "skills": {}}
    for d, n in names.items():
        for p in [p for p in files if p.startswith(f"{PREFIX}{d}/")]:
            rel = p[len(f"{PREFIX}{d}/"):]
            out = SKILLS / n / rel
            out.parent.mkdir(parents=True, exist_ok=True)
            data = raw[p]
            if rel.endswith(".md"):
                data = rewrite(data.decode("utf-8"), p, names, sha).encode("utf-8")
            out.write_bytes(data)
        record["skills"][n] = {"upstream_dir": f"{PREFIX}{d}", "sha256": digest(SKILLS / n)}
    RECORD.write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
    print(f"Imported {len(names)} skills from {GH}@{sha[:12]}: {', '.join(names.values())}")
    return 0


def old_names() -> list[str]:
    if not RECORD.is_file():
        return []
    return list(json.loads(RECORD.read_text(encoding="utf-8")).get("skills", {}))


def check() -> int:
    """Offline: the copies in skills/ are exactly what the record says."""
    if not RECORD.is_file():
        print("no upstream-mujoco.json", file=sys.stderr)
        return 1
    bad = [n for n, info in json.loads(RECORD.read_text(encoding="utf-8"))["skills"].items()
           if not (SKILLS / n).is_dir() or digest(SKILLS / n) != info["sha256"]]
    if bad:
        print(f"edited or missing since the last sync: {', '.join(bad)}", file=sys.stderr)
        return 1
    print("MuJoCo skills match upstream-mujoco.json")
    return 0


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--ref", default="main", help="branch, tag or commit (default: main)")
    p.add_argument("--check", action="store_true", help="verify local copies, no network")
    a = p.parse_args(argv)
    return check() if a.check else sync(a.ref)


if __name__ == "__main__":
    sys.exit(main())
