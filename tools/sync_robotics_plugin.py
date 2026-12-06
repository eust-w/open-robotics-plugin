#!/usr/bin/env python3
"""Mirror google-deepmind/robotics-antigravity-plugin into this repository.

Upstream keeps the plugin in plugins/robotics/. This script copies its skills/,
rules/ and sidecars/ byte for byte, plugin.json to upstream-plugin.json and the
small assets/logo.svg that plugin.json points at. The large demo media
(cookie_factory_*.gif, infographic.png) and upstream's README are not copied.

Every mirrored file is recorded in upstream-robotics.json with its git blob
hash, so `--check` can prove, offline, that the copies are untouched.

Usage:
  python3 tools/sync_robotics_plugin.py                 # latest main
  python3 tools/sync_robotics_plugin.py --ref v0.1.14   # a tag or commit
  python3 tools/sync_robotics_plugin.py --check         # offline verification

Only api.github.com is used, so it works where raw.githubusercontent.com is
blocked. The official MuJoCo skills in skills/ are managed by
sync_mujoco_skills.py and are left alone. Stdlib only.
"""
from __future__ import annotations

import argparse
import base64
import hashlib
import json
import sys
import time
import urllib.request
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
RECORD = REPO / "upstream-robotics.json"
MUJOCO_RECORD = REPO / "upstream-mujoco.json"
GH = "google-deepmind/robotics-antigravity-plugin"
PREFIX = "plugins/robotics/"
MIRRORED_DIRS = ("skills/", "rules/", "sidecars/")
RENAMED = {"plugin.json": "upstream-plugin.json", "assets/logo.svg": "assets/logo.svg"}
SKIPPED = {
    "README.md": "upstream's own README; this repository has its own",
    "assets/cookie_factory_real.gif": "large demo media",
    "assets/cookie_factory_sim.gif": "large demo media",
    "assets/infographic.png": "large demo media",
}
UA = {"User-Agent": "open-robotics-plugin-sync", "Accept": "application/vnd.github+json"}


def api(path: str, tries: int = 3):
    for i in range(tries):
        try:
            req = urllib.request.Request(f"https://api.github.com/{path}", headers=UA)
            with urllib.request.urlopen(req, timeout=30) as r:
                return json.loads(r.read())
        except OSError:
            if i == tries - 1:
                raise
            time.sleep(2 * (i + 1))


def blob_sha(data: bytes) -> str:
    """The hash git uses for a file's content (`git hash-object`)."""
    return hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()


def local_path(upstream_rel: str) -> str | None:
    if upstream_rel in RENAMED:
        return RENAMED[upstream_rel]
    if upstream_rel.startswith(MIRRORED_DIRS):
        return upstream_rel
    return None


def official_mujoco() -> set[str]:
    try:
        return set(json.loads(MUJOCO_RECORD.read_text(encoding="utf-8"))["skills"])
    except (OSError, ValueError, KeyError):
        return set()


def load_record() -> dict:
    return json.loads(RECORD.read_text(encoding="utf-8")) if RECORD.is_file() else {"files": {}}


def sync(ref: str) -> int:
    commit = api(f"repos/{GH}/commits/{ref}")["sha"]
    tree = api(f"repos/{GH}/git/trees/{commit}?recursive=1")
    if tree.get("truncated"):
        print("upstream tree listing was truncated; refusing to sync partially", file=sys.stderr)
        return 2
    wanted, unknown = {}, []
    for e in tree["tree"]:
        if e["type"] != "blob" or not e["path"].startswith(PREFIX):
            continue
        rel = e["path"][len(PREFIX):]
        dest = local_path(rel)
        if dest is not None:
            wanted[dest] = {"upstream": rel, "blob": e["sha"]}
        elif rel not in SKIPPED:
            unknown.append(rel)
    clash = {d.split("/")[1] for d in wanted if d.startswith("skills/")} & official_mujoco()
    if clash:
        print(f"upstream now has skills named like the official MuJoCo ones: {sorted(clash)}; "
              "resolve this by hand", file=sys.stderr)
        return 2

    old = load_record()["files"]
    changed = removed = 0
    for dest, info in wanted.items():
        p = REPO / dest
        if p.is_file() and blob_sha(p.read_bytes()) == info["blob"]:
            continue
        data = base64.b64decode(api(f"repos/{GH}/git/blobs/{info['blob']}")["content"])
        if blob_sha(data) != info["blob"]:
            print(f"download of {dest} does not match its hash; stopping", file=sys.stderr)
            return 1
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(data)
        changed += 1
    for dest in set(old) - set(wanted):
        p = REPO / dest
        if p.is_file():
            p.unlink()
            removed += 1
            for d in p.parents:
                if d == REPO or any(d.iterdir()):
                    break
                d.rmdir()

    version = json.loads((REPO / "upstream-plugin.json").read_text(encoding="utf-8")).get("version")
    record = {"repository": f"https://github.com/{GH}", "path": PREFIX, "commit": commit,
              "version": version, "not_copied": SKIPPED,
              "files": {k: wanted[k] for k in sorted(wanted)}}
    RECORD.write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
    print(f"{GH}@{commit[:12]} (v{version}): {len(wanted)} files, {changed} written, "
          f"{removed} removed.")
    if unknown:
        print("New upstream files outside the mirrored folders, not copied: " + ", ".join(unknown))
    return 0


def check() -> int:
    """Offline: mirrored files match the record, and nothing extra was added."""
    files = load_record()["files"]
    if not files:
        print("no upstream-robotics.json; run a sync first", file=sys.stderr)
        return 1
    bad = [d for d, info in files.items()
           if not (REPO / d).is_file() or blob_sha((REPO / d).read_bytes()) != info["blob"]]
    official = official_mujoco()
    extra = []
    for top in ("skills", "rules", "sidecars"):
        for f in (REPO / top).rglob("*"):
            rel = f.relative_to(REPO).as_posix()
            if (f.is_file() and rel not in files and "__pycache__" not in f.parts
                    and f.name != ".DS_Store"
                    and not (top == "skills" and f.relative_to(REPO).parts[1] in official)):
                extra.append(rel)
    for label, items in (("changed or missing", bad), ("not from upstream", extra)):
        if items:
            print(f"{label}: " + ", ".join(sorted(items)[:20])
                  + (f" ... and {len(items) - 20} more" if len(items) > 20 else ""), file=sys.stderr)
    if bad or extra:
        return 1
    print(f"Upstream robotics plugin files match upstream-robotics.json ({len(files)} files)")
    return 0


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--ref", default="main", help="branch, tag or commit (default: main)")
    p.add_argument("--check", action="store_true", help="verify local copies, no network")
    a = p.parse_args(argv)
    return check() if a.check else sync(a.ref)


if __name__ == "__main__":
    sys.exit(main())
