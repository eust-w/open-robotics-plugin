#!/usr/bin/env python3
"""open-robotics-plugin installer: one skill source, many agent harnesses.

Usage:
  orp.py list
  orp.py install   --target TARGET [--scope user|project] [--dest DIR]
                   [--skills a,b,c] [--with-related] [--no-deps]
                   [--force] [--dry-run]
  orp.py uninstall --target TARGET [--scope user|project] [--dest DIR]
  orp.py status    [--target TARGET] [--dest DIR]
  orp.py update    [--target TARGET] [--dest DIR] [--dry-run]

Stdlib only. Every install writes a per-target manifest
(.orp-manifest.<target>.json) so that uninstall removes exactly what was
installed, and edits to shared files (CLAUDE.md, AGENTS.md, ...) are limited
to a marked block. Files that exist and were not installed by this tool are
never overwritten unless --force is given.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
SKILLS_SRC = REPO / "skills"
RULES_SRC = REPO / "rules"
SIDECARS_SRC = REPO / "sidecars"
NOTES_SRC = REPO / "adapters" / "harness_notes.md"
SHORT_DESC_SRC = REPO / "adapters" / "short_descriptions.json"
# Targets whose harness shortens long skill lists; they get the compact
# descriptions unless --descriptions full is given.
SHORT_DESC_TARGETS = ("codex", "gemini")
LEGACY_MANIFEST = ".orp-manifest.json"
BEGIN = "<!-- BEGIN open-robotics-plugin -->"
END = "<!-- END open-robotics-plugin -->"
RULES_DIR_NAME = "_orp_rules"
SAFETY_RULE = "physical_robot_safety.md"
NOTES_NAME = "harness_notes.md"
CHATGPT_INSTRUCTIONS_MAX = 7800   # Custom GPT instructions limit is 8000 chars
CHATGPT_KNOWLEDGE_MAX_FILES = 20  # Custom GPT knowledge file limit

# Dependencies a skill states in prose, by name, rather than as a link.
EXTRA_REQUIRES = {
    # "mujoco-studio — required whenever you write or edit sim_plugin.py, ..."
    "mujoco-studio-sidecar": {"mujoco-studio"},
}
MUJOCO_RECORD = REPO / "upstream-mujoco.json"


def official_mujoco_skills() -> set[str]:
    """Skills imported from google-deepmind/mujoco by tools/sync_mujoco_skills.py."""
    try:
        return set(json.loads(MUJOCO_RECORD.read_text(encoding="utf-8"))["skills"])
    except (OSError, ValueError, KeyError):
        return set()


# Skills that can move real hardware. Their safety rule must be reachable.
HARDWARE_SKILLS = {
    "so101-bringup", "i2rt-yam-bringup", "fr3-duo-control", "pick-and-place",
    "workspace-calibration", "visual-servoing", "iteration", "mujoco-playground",
}


# --------------------------------------------------------------------------
# Skill discovery
# --------------------------------------------------------------------------
def parse_frontmatter(text: str) -> dict:
    text = text.replace("\r\n", "\n")
    m = re.match(r"---\n(.*?)\n---\n", text, re.S)
    out = {"name": "", "description": ""}
    if not m:
        return out
    lines = m.group(1).split("\n")
    i = 0
    while i < len(lines):
        line = lines[i]
        km = re.match(r"(name|description):\s*(.*)$", line)
        if km:
            key, val = km.group(1), km.group(2).strip()
            if val in (">-", ">", "|", "|-"):
                buf = []
                i += 1
                while i < len(lines) and (lines[i].startswith(" ") or not lines[i].strip()):
                    buf.append(lines[i].strip())
                    i += 1
                out[key] = " ".join(b for b in buf if b)
                continue
            out[key] = val.strip("'\"")
        i += 1
    return out


def discover_skills() -> dict[str, dict]:
    skills = {}
    for d in sorted(SKILLS_SRC.iterdir()):
        md = d / "SKILL.md"
        if md.is_file():
            fm = parse_frontmatter(md.read_text(encoding="utf-8"))
            skills[d.name] = {"dir": d, "name": fm["name"] or d.name,
                              "description": fm["description"]}
    return skills


def skill_refs(skills: dict, name: str) -> tuple[set[str], set[str]]:
    """(required, related) skills referenced by `name`.

    required: `name` uses a file inside the other skill (a script it imports
    or runs, a reference document), so it breaks without it.
    related:  `name` only links the other skill's SKILL.md ("see also").
    """
    required, related = set(), set()
    for f in skills[name]["dir"].rglob("*"):
        if f.suffix not in (".md", ".py") or not f.is_file():
            continue
        text = f.read_text(encoding="utf-8", errors="ignore")
        for m in re.finditer(r"(?:\.\./|skills/)([a-z0-9][a-z0-9-]*)/([A-Za-z0-9_.-]+)", text):
            other, part = m.group(1), m.group(2)
            if other in skills and other != name:
                (related if part == "SKILL.md" else required).add(other)
        if f.suffix == ".py":  # paths built in code: Path(...) / "<skill>" / "scripts"
            for other in skills:
                if other != name and re.search(
                        r"[\"']" + re.escape(other) + r"[\"']\s*(?:/|,)\s*[\"']scripts[\"']", text):
                    required.add(other)
    required |= {s for s in EXTRA_REQUIRES.get(name, ()) if s in skills}
    return required, related - required


def with_deps(skills: dict, want: list[str], related: bool = False) -> list[str]:
    """`want` plus everything it requires, transitively. With related=True the
    skills that the selection merely links to are added as well."""
    seen, todo = set(), list(want)
    while todo:
        n = todo.pop()
        if n not in seen:
            seen.add(n)
            req, rel = skill_refs(skills, n)
            todo.extend((req | rel if related else req) - seen)
    return [n for n in skills if n in seen]


def unlink_absent(text: str, absent: set[str]) -> str:
    """Turn links to skills that are not installed into plain text that says
    so, instead of leaving links to files that do not exist."""
    if not absent:
        return text
    names = "|".join(sorted(map(re.escape, absent), key=len, reverse=True))
    return re.sub(r"\[([^\]]*)\]\((?:\.\./)+(?:skills/)?(" + names + r")/[^)\s]*\)",
                  r"\1 (skill `\2` is not installed)", text)


# --------------------------------------------------------------------------
# Plan: targets only describe what to write; cmd_install applies it
# --------------------------------------------------------------------------
class Plan:
    def __init__(self):
        self.writes: dict[Path, tuple[bytes, int | None]] = {}
        self.blocks: dict[Path, str] = {}

    def write(self, path: Path, content: str | bytes, mode: int | None = None):
        if isinstance(content, str):
            content = content.encode("utf-8")
        self.writes[norm(path)] = (content, mode)

    def block(self, path: Path, body: str):
        """Insert/replace the marked block in a shared file."""
        self.blocks[norm(path)] = body


def norm(p: Path) -> Path:
    return Path(os.path.normpath(str(p)))


def strip_block(text: str) -> str:
    return re.sub(re.escape(BEGIN) + r".*?" + re.escape(END) + r"\n?", "", text, flags=re.S)


def write_block(path: Path, body: str):
    path.parent.mkdir(parents=True, exist_ok=True)
    existing = strip_block(path.read_text(encoding="utf-8")) if path.exists() else ""
    sep = "\n\n" if existing.strip() else ""
    path.write_text(existing.rstrip() + sep + f"{BEGIN}\n{body.strip()}\n{END}\n",
                    encoding="utf-8")


def show(path: Path, base: Path | None) -> str:
    """Path as written into generated text: project-relative when possible,
    `~/...` under the home directory, never a machine-specific absolute path
    unless there is no alternative. Always forward slashes."""
    path = norm(path)
    if base is not None:
        try:
            return path.relative_to(norm(base)).as_posix()
        except ValueError:
            pass
    try:
        return "~/" + path.relative_to(norm(Path.home())).as_posix()
    except ValueError:
        return path.as_posix()


def preamble(name: str, rules_rel: str) -> str:
    """Note put at the top of every installed SKILL.md outside Antigravity, so
    the safety rule and the tool translation notes are reachable from the
    skill itself, whether or not the harness loads an instruction file."""
    out = "> **open-robotics-plugin install note.** "
    if name in HARDWARE_SKILLS:
        out += (f"This skill can move a real robot: read "
                f"[{SAFETY_RULE}]({rules_rel}/{SAFETY_RULE}) first, and never run "
                "real-hardware motion unless the user is present with an emergency "
                "stop in reach. Never exceed the speed ceiling in this skill or the "
                "safety rule, even when the user asks for more: say the request is "
                "over the ceiling and cap it. ")
    out += ("Written for Google Antigravity: if it names a tool, variable or pane "
            f"you do not have, see [{NOTES_NAME}]({rules_rel}/{NOTES_NAME}).")
    return out + "\n\n"


def short_descriptions() -> dict[str, str]:
    if not SHORT_DESC_SRC.is_file():
        return {}
    data = json.loads(SHORT_DESC_SRC.read_text(encoding="utf-8"))
    return {k: v for k, v in data.items() if not k.startswith("_")}


def set_description(text: str, desc: str) -> str:
    """Replace the frontmatter `description` (one line or a folded block)."""
    m = re.match(r"---\n(.*?\n)---\n", text, re.S)
    if not m:
        return text
    fm = re.sub(r"^description:[^\n]*\n(?:[ \t]+[^\n]*\n|[ \t]*\n(?=[ \t]))*",
                "description: " + json.dumps(desc, ensure_ascii=False) + "\n",
                m.group(1), count=1, flags=re.M)
    return "---\n" + fm + "---\n" + text[m.end():]


def copy_skill(plan: Plan, name: str, src: Path, dst: Path, rules_rel: str | None,
               absent: set[str] = frozenset(), desc: str | None = None):
    """rules_rel: where the rules dir is, relative to the installed skill dir.
    None keeps the files byte-identical to upstream (Antigravity layout).
    absent: skills that exist in this repo but are not part of this install.
    desc: replacement frontmatter description (None keeps upstream's)."""
    for f in sorted(src.rglob("*")):
        if f.is_dir() or "__pycache__" in f.parts or f.name == ".DS_Store":
            continue
        rel = f.relative_to(src)
        mode = None
        if f.suffix == ".py" or os.access(f, os.X_OK):
            mode = f.stat().st_mode & 0o777
        if rules_rel is None or f.suffix != ".md":
            plan.write(dst / rel, f.read_bytes(), mode)
            continue
        text = unlink_absent(f.read_text(encoding="utf-8").replace("\r\n", "\n"), absent)
        if rules_rel != "../../rules":  # upstream links already fit that layout
            up = "../" * (len(rel.parts) - 1)
            text = re.sub(r"(?:\.\./)+rules/", up + rules_rel + "/", text)
        if rel.as_posix() == "SKILL.md":
            if desc:
                text = set_description(text, desc)
            m = re.match(r"---\n.*?\n---\n", text, re.S)
            head = m.group(0) if m else ""
            text = head + "\n" + preamble(name, rules_rel) + text[len(head):].lstrip("\n")
        plan.write(dst / rel, text, mode)


def copy_rules(plan: Plan, dst: Path, notes: dict | None, in_skills_dir: bool = False,
               absent: set[str] = frozenset()):
    """Copy rules; `notes` fills the harness translation notes (None = skip).

    in_skills_dir: rules sit inside the skills dir (native layout), so their
    `../skills/<name>/` links become `../<name>/`.
    """
    for f in sorted(RULES_SRC.glob("*.md")):
        text = f.read_text(encoding="utf-8")
        if notes is not None:  # None = Antigravity: keep upstream bytes
            text = unlink_absent(text, absent)
        if in_skills_dir:
            text = text.replace("](../skills/", "](../")
        plan.write(dst / f.name, text)
    if notes is not None and NOTES_SRC.is_file():
        text = NOTES_SRC.read_text(encoding="utf-8")
        for k, v in notes.items():
            text = text.replace("{" + k + "}", v)
        plan.write(dst / NOTES_NAME, text)


# --------------------------------------------------------------------------
# Generated text
# --------------------------------------------------------------------------
def safety_only_block(rules_path: str) -> str:
    return (
        "## Robotics real-robot safety (open-robotics-plugin)\n\n"
        f"Before commanding ANY physical robot motion, read "
        f"`{rules_path}/{SAFETY_RULE}` and follow it. Never run real-hardware "
        "motion unless the user is present with an emergency stop in reach. "
        "Never exceed a robot's speed ceiling, even when asked: say the request "
        "is over the ceiling and cap it."
    )


def notes_line(rules_path: str, plugin_dir: str) -> str:
    return (
        "The robotics skills were written for Google Antigravity. When one "
        "names a tool, variable or pane you do not have (`run_command`, "
        "`$PLUGIN_DIR`, `$SKILL_DIR`, `<ArtifactDir>`, the aux pane, ...), read "
        f"`{rules_path}/{NOTES_NAME}` for the equivalent. Here "
        f"`PLUGIN_DIR` is `{plugin_dir}`."
    )


def index_block(skills: dict, skills_path: str, rules_path: str,
                plugin_dir: str | None = None, desc_limit: int = 300,
                locate: str | None = None) -> str:
    lines = [
        "## Robotics skills (open-robotics-plugin)",
        "",
        "**Real-robot safety (mandatory):** before commanding ANY physical robot "
        f"motion, read `{rules_path}/{SAFETY_RULE}` and follow it. A moving robot "
        "can injure people; never run real-hardware motion without the user "
        "present and an emergency stop within reach. Simulation-only work does "
        "not need hardware confirmation.",
        "",
        locate or (
            f"Skills live in `{skills_path}/<name>/SKILL.md`. When a task matches a "
            "description below, read that SKILL.md fully before acting."),
        "",
    ]
    if plugin_dir is not None:
        lines += [notes_line(rules_path, plugin_dir), ""]
    for name, s in skills.items():
        desc = s["description"]
        desc = desc if len(desc) <= desc_limit else desc[:desc_limit - 3].rstrip() + "..."
        hw = " **[real hardware]**" if name in HARDWARE_SKILLS else ""
        lines.append(f"- `{name}`{hw}: {desc}")
    return "\n".join(lines)


# --------------------------------------------------------------------------
# Targets. Each returns the install root (where the manifest lives).
# --------------------------------------------------------------------------
def native_skills(plan, skills, home: Path, base: Path | None, harness: str,
                  mem: Path | None = None, rule: tuple[Path, str] | None = None):
    """Harnesses that load SKILL.md directories natively from <home>/skills.

    mem:  shared instruction file that gets a marked safety block.
    rule: (path, frontmatter) of an always-on rule file owned by this tool.
    """
    skills_dir = home / "skills"
    rules_dir = skills_dir / RULES_DIR_NAME
    absent = set(discover_skills()) - set(skills)
    for name, s in skills.items():
        copy_skill(plan, name, s["dir"], skills_dir / name, f"../{RULES_DIR_NAME}", absent,
                   s.get("short"))
    rules_p, plugin_p = show(rules_dir, base), show(home, base)
    copy_rules(plan, rules_dir, {"harness": harness, "plugin_dir": plugin_p,
                                 "skills_dir": show(skills_dir, base), "rules_dir": rules_p},
               in_skills_dir=True, absent=absent)
    text = safety_only_block(rules_p) + "\n\n" + notes_line(rules_p, plugin_p)
    if mem is not None:
        plan.block(mem, text)
    if rule is not None:
        plan.write(rule[0], rule[1] + text + "\n")
    return home


def native_target(harness: str, project: dict, user: dict, dest_layout: dict):
    """Build a target from per-scope layouts.

    Each layout maps `home` (parent of `skills/`) and optionally `mem` and
    `rule` to paths relative to the scope base (project dir, home dir, --dest).
    `rule_header` is the frontmatter that makes the rule always-on.
    """
    def fn(plan, skills, scope, dest):
        if dest:
            layout, start, base = dest_layout, dest, None
        elif scope == "user":
            layout, start, base = user, Path.home(), None
        else:
            layout, start, base = project, Path.cwd(), Path.cwd()
        mem = start / layout["mem"] if layout.get("mem") else None
        rule = (start / layout["rule"], layout["rule_header"]) if layout.get("rule") else None
        return native_skills(plan, skills, start / layout["home"], base, harness, mem, rule)
    return fn


CURSOR_HDR = "---\ndescription: Real-robot safety rules\nalwaysApply: true\n---\n"
WINDSURF_HDR = "---\ntrigger: always_on\n---\n"

t_claude = native_target(
    "Claude Code",
    project={"home": ".claude", "mem": "CLAUDE.md"},
    user={"home": ".claude", "mem": ".claude/CLAUDE.md"},
    dest_layout={"home": ".", "mem": "CLAUDE.md"})
# `.agents/skills` + AGENTS.md is also read by Gemini CLI, Cursor, Roo Code,
# opencode, Zed and Copilot according to their docs (see docs/harnesses.md).
# Codex and Gemini CLI share `.agents/skills`: Gemini reads it before
# `.gemini/skills`, so a second copy there only produced "skill conflict"
# warnings (seen with Gemini CLI 0.38). Both targets can be installed side by
# side; each keeps its own manifest and instruction file.
AGENTS_HARNESS = "an agent that reads `.agents/skills` (Codex, Gemini CLI, opencode, ...)"
t_codex = native_target(
    AGENTS_HARNESS,
    project={"home": ".agents", "mem": "AGENTS.md"},
    user={"home": ".agents", "mem": ".codex/AGENTS.md"},
    dest_layout={"home": ".", "mem": "AGENTS.md"})
t_gemini = native_target(
    AGENTS_HARNESS,
    project={"home": ".agents", "mem": "GEMINI.md"},
    user={"home": ".agents", "mem": ".gemini/GEMINI.md"},
    dest_layout={"home": ".", "mem": "GEMINI.md"})
t_cursor = native_target(
    "Cursor",
    project={"home": ".cursor", "rule": ".cursor/rules/orp-safety.mdc", "rule_header": CURSOR_HDR},
    user={"home": ".cursor"},  # Cursor has no on-disk user rules
    dest_layout={"home": ".", "rule": "rules/orp-safety.mdc", "rule_header": CURSOR_HDR})
t_windsurf = native_target(
    "Windsurf",
    project={"home": ".windsurf", "rule": ".windsurf/rules/orp-safety.md", "rule_header": WINDSURF_HDR},
    user={"home": ".codeium/windsurf"},
    dest_layout={"home": ".", "rule": "rules/orp-safety.md", "rule_header": WINDSURF_HDR})
t_cline = native_target(
    "Cline",
    project={"home": ".cline", "rule": ".clinerules/orp-safety.md", "rule_header": ""},
    user={"home": ".cline"},
    dest_layout={"home": ".", "rule": "rules/orp-safety.md", "rule_header": ""})
t_copilot = native_target(
    "GitHub Copilot",
    project={"home": ".github", "mem": ".github/copilot-instructions.md"},
    user={"home": ".copilot", "mem": ".copilot/copilot-instructions.md"},
    dest_layout={"home": ".", "mem": "copilot-instructions.md"})


def t_antigravity(plan, skills, scope, dest):
    # Upstream layout, so ../../rules links and the sidecar work unmodified.
    root = (dest or (Path.home() / ".gemini" / "config" / "plugins")) / "robotics"
    for name, s in skills.items():
        copy_skill(plan, name, s["dir"], root / "skills" / name, None)
    copy_rules(plan, root / "rules", None)
    if SIDECARS_SRC.is_dir():
        for f in sorted(SIDECARS_SRC.rglob("*")):
            if f.is_file() and f.name != ".DS_Store":
                plan.write(root / "sidecars" / f.relative_to(SIDECARS_SRC), f.read_bytes())
    manifest = REPO / "upstream-plugin.json"
    if manifest.exists():
        plan.write(root / "plugin.json", manifest.read_bytes())
        logo = json.loads(manifest.read_text(encoding="utf-8")).get("logo")
        if logo and (REPO / logo).is_file():  # plugin.json points at it
            plan.write(root / logo, (REPO / logo).read_bytes())
    return root


def t_agents_md(plan, skills, scope, dest):
    """Fallback for agents with no skill loader that still read AGENTS.md:
    skills go to <root>/orp/ and AGENTS.md gets an index of them."""
    if dest:
        root, base = dest, dest
    elif scope == "user":
        root, base = Path.home(), None
    else:
        root, base = Path.cwd(), Path.cwd()
    orp = root / "orp"
    absent = set(discover_skills()) - set(skills)
    for name, s in skills.items():
        copy_skill(plan, name, s["dir"], orp / "skills" / name, "../../rules", absent,
                   s.get("short"))
    sp, rp, pp = show(orp / "skills", base), show(orp / "rules", base), show(orp, base)
    copy_rules(plan, orp / "rules", {"harness": "an AGENTS.md-aware agent", "plugin_dir": pp,
                                     "skills_dir": sp, "rules_dir": rp}, absent=absent)
    plan.block(root / "AGENTS.md", index_block(skills, sp, rp, pp))
    return root


def chatgpt_instructions(skills) -> str:
    note = (
        "\n\nENVIRONMENT NOTE: ChatGPT cannot access USB/serial devices or the "
        "user's robot. Use these skills for MuJoCo simulation, planning, code "
        "generation, review and debugging (Code Interpreter). Give the user "
        "scripts to run locally for any real-hardware step, and require their "
        "confirmation per the safety rule. Skills name Google Antigravity "
        "tools and paths; the Knowledge file `orp-harness-notes.md` explains "
        "how to read them."
    )
    locate = ("Each skill is in your Knowledge under a heading `# SKILL: <name>`. "
              "When a task matches a description below, read that skill fully "
              "before acting. Rules are in the Knowledge file `orp-rules.md`.")
    for limit in (300, 220, 160, 120, 80, 50):
        instr = index_block(skills, "", "orp-rules.md#", None, limit, locate) + note
        if len(instr) <= CHATGPT_INSTRUCTIONS_MAX:
            break
    return instr.replace(f"`orp-rules.md#/{SAFETY_RULE}`",
                         f"`{SAFETY_RULE}` in the Knowledge file `orp-rules.md`")


def t_chatgpt(plan, skills, scope, dest):
    """Custom GPT / Project bundle. Upload by hand; ChatGPT cannot reach hardware.

    Knowledge uploads are flat and limited in number, so everything goes into
    at most CHATGPT_KNOWLEDGE_MAX_FILES flat files.
    """
    root = (dest or Path.cwd() / "dist") / "chatgpt"
    know = root / "knowledge"
    plan.write(root / "instructions.md", chatgpt_instructions(skills) + "\n")

    def flat_links(text):
        return re.sub(r"(?:\.\./)+rules/[A-Za-z0-9_]+\.md", "orp-rules.md", text)

    docs = []
    for name, s in skills.items():
        text = (s["dir"] / "SKILL.md").read_text(encoding="utf-8")
        docs.append((name, f"# SKILL: {name}\n\n{flat_links(text)}\n"))
    # Two slots are taken by the rules file and the harness notes.
    extra = len(docs) - (CHATGPT_KNOWLEDGE_MAX_FILES - 2)
    if extra > 0:  # merge the smallest skills into one file to fit the limit
        docs.sort(key=lambda d: len(d[1]))
        merged, docs = docs[:extra + 1], docs[extra + 1:]
        plan.write(know / "orp-skills-misc.md", "\n\n".join(t for _, t in merged))
    for name, text in docs:
        plan.write(know / f"orp-skill-{name}.md", text)
    rules = [f"# RULE: {f.name}\n\n{f.read_text(encoding='utf-8')}\n"
             for f in sorted(RULES_SRC.glob("*.md"))]
    plan.write(know / "orp-rules.md", "\n\n".join(rules))
    if NOTES_SRC.is_file():
        notes = NOTES_SRC.read_text(encoding="utf-8")
        for k, v in {"harness": "ChatGPT", "plugin_dir": "(scripts are not uploaded; "
                     "ask the user to run them from their clone of the repo)",
                     "skills_dir": "skills", "rules_dir": "orp-rules.md"}.items():
            notes = notes.replace("{" + k + "}", v)
        plan.write(know / "orp-harness-notes.md", notes)
    plan.write(root / "README.txt",
               "1) Create a Custom GPT (or Project). 2) Paste instructions.md into "
               "Instructions. 3) Upload every file in knowledge/ as Knowledge "
               f"(at most {CHATGPT_KNOWLEDGE_MAX_FILES} files, by design). "
               "4) Enable Code Interpreter. Scripts (.py) are not in the bundle; "
               "run them locally from the repo.\n")
    return root


# target -> (function, description, supported scopes; first is the default)
TARGETS = {
    "claude": (t_claude, "Claude Code (.claude/skills + CLAUDE.md)", ("project", "user")),
    "codex": (t_codex, "OpenAI Codex CLI (.agents/skills + AGENTS.md; also Roo, opencode, Zed)", ("project", "user")),
    "gemini": (t_gemini, "Gemini CLI (.gemini/skills + GEMINI.md)", ("project", "user")),
    "antigravity": (t_antigravity, "Google Antigravity (upstream plugin layout + sidecar)", ("user",)),
    "cursor": (t_cursor, "Cursor (.cursor/skills + always-on safety rule)", ("project", "user")),
    "windsurf": (t_windsurf, "Windsurf (.windsurf/skills + always-on safety rule)", ("project", "user")),
    "cline": (t_cline, "Cline (.cline/skills + .clinerules safety rule)", ("project", "user")),
    "copilot": (t_copilot, "GitHub Copilot (.github/skills + copilot-instructions.md)", ("project", "user")),
    "agents-md": (t_agents_md, "Fallback: no skill loader, reads AGENTS.md (orp/ + index)", ("project", "user")),
    "chatgpt": (t_chatgpt, "ChatGPT Custom GPT / Project bundle (manual upload)", ("project",)),
}
NO_RELOAD_TARGETS = ("agents-md", "chatgpt")
# Install roots used by earlier versions, relative to the project or home
# directory. An install found there is moved to the current root.
LEGACY_ROOTS = {"gemini": ".gemini"}


# --------------------------------------------------------------------------
# Manifests
# --------------------------------------------------------------------------
def manifest_path(root: Path, target: str) -> Path:
    return root / f".orp-manifest.{target}.json"


def load_manifests(root: Path) -> dict[str, dict]:
    """All manifests in `root`, keyed by target, with absolute paths.

    Reads the pre-per-target `.orp-manifest.json` too when no newer manifest
    exists for its target.
    """
    out = {}
    found = sorted(root.glob(".orp-manifest.*.json")) if root.is_dir() else []
    for mf in [*found, root / LEGACY_MANIFEST]:
        try:
            data = json.loads(mf.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        target = data.get("target")
        if not isinstance(target, str) or target in out:
            continue
        out[target] = {
            "path": mf,
            "source": data.get("source", ""),
            "options": data.get("options"),
            "files": {norm(root / f) for f in data.get("files", [])},
            "blocks": {norm(root / b) for b in data.get("blocks", [])},
        }
    return out


def source_commit() -> str:
    """Short commit of this checkout, recorded so `status` can show what an
    install came from. Empty when git is unavailable."""
    try:
        r = subprocess.run(["git", "-C", str(REPO), "rev-parse", "--short", "HEAD"],
                           capture_output=True, text=True, timeout=10)
        return r.stdout.strip() if r.returncode == 0 else ""
    except (OSError, subprocess.SubprocessError):
        return ""


def rel_to_root(path: Path, root: Path) -> str:
    try:
        return Path(os.path.relpath(path, root)).as_posix()
    except ValueError:  # different drive on Windows
        return path.as_posix()


def prune_empty_dirs(dirs, root: Path):
    """Remove now-empty directories, never climbing above `root`."""
    root = norm(root)
    for start in sorted(set(dirs), key=lambda p: -len(p.parts)):
        d = start
        if not (d == root or root in d.parents):  # e.g. a rule dir beside root
            try:
                d.rmdir()
            except OSError:
                pass
            continue
        while d == root or root in d.parents:
            if d.exists():  # already removed: keep climbing
                try:
                    d.rmdir()
                except OSError:
                    break
            d = d.parent


def resolve_scope(a) -> str | None:
    allowed = TARGETS[a.target][2]
    if a.scope is None or a.dest:
        return a.scope or allowed[0]
    if a.scope not in allowed:
        print(f"--target {a.target} does not support --scope {a.scope} "
              f"(supported: {', '.join(allowed)}). Use --dest to pick a folder yourself.",
              file=sys.stderr)
        return None
    return a.scope


# --------------------------------------------------------------------------
# CLI
# --------------------------------------------------------------------------
def cmd_install(a) -> int:
    all_skills = discover_skills()
    skills = all_skills
    want = None
    if a.skills:
        want = [s.strip() for s in a.skills.split(",") if s.strip()]
        missing = [w for w in want if w not in all_skills]
        if missing:
            print(f"unknown skills: {', '.join(missing)}", file=sys.stderr)
            return 2
        chosen = want if a.no_deps else with_deps(all_skills, want, a.with_related)
        added = [n for n in chosen if n not in want]
        if added:
            print(f"Also installing skills the selection needs: {', '.join(added)}")
        related = sorted(set().union(*[skill_refs(all_skills, n)[1] for n in chosen]) - set(chosen))
        if related:
            print(f"Related skills not installed (add --with-related to include): {', '.join(related)}")
        skills = {k: v for k, v in all_skills.items() if k in chosen}
    official = official_mujoco_skills()
    if a.target == "antigravity" and not a.skills and official & set(skills):
        # The Antigravity marketplace already ships these in its MuJoCo plugin.
        skills = {k: v for k, v in skills.items() if k not in official}
        print("Skipping the official MuJoCo skills: the Antigravity marketplace ships them "
              "in its MuJoCo plugin. Name them with --skills to install them here anyway.")
    mode = a.descriptions or ("short" if a.target in SHORT_DESC_TARGETS else "full")
    if mode == "short" and a.target != "antigravity":
        short = short_descriptions()
        skills = {k: dict(v, description=short[k], short=short[k]) if k in short else v
                  for k, v in skills.items()}
    scope = resolve_scope(a)
    if scope is None:
        return 2
    dest = Path(a.dest).expanduser().resolve() if a.dest else None
    plan = Plan()
    root = norm(TARGETS[a.target][0](plan, skills, scope, dest))

    manifests = load_manifests(root)
    prev = manifests.get(a.target, {"files": set(), "blocks": set(), "path": None})
    others = set().union(*[m["files"] for t, m in manifests.items() if t != a.target])
    conflicts = [p for p, (content, _) in plan.writes.items()
                 if p.exists() and p not in prev["files"] and p not in others
                 and p.read_bytes() != content]
    blocked = sorted({q for p in [*plan.writes, *plan.blocks] for q in p.parents if q.is_file()})
    if blocked:
        print("cannot create folders because these are files: "
              + ", ".join(map(str, blocked)), file=sys.stderr)
        return 3
    if conflicts and not a.force:
        print(f"{len(conflicts)} existing file(s) were not installed by this tool and "
              "would be overwritten:", file=sys.stderr)
        for p in conflicts[:10]:
            print(f"  {p}", file=sys.stderr)
        if len(conflicts) > 10:
            print(f"  ... and {len(conflicts) - 10} more", file=sys.stderr)
        print("Nothing was written. Move them away, pick another --dest, or pass "
              "--force to overwrite.", file=sys.stderr)
        return 3
    stale = prev["files"] - set(plan.writes) - others
    legacy = None
    if not dest and a.target in LEGACY_ROOTS:
        old_root = norm((Path.home() if scope == "user" else Path.cwd()) / LEGACY_ROOTS[a.target])
        if old_root != root:
            old = load_manifests(old_root)
            if a.target in old:
                legacy = (old_root, old[a.target])
                keep = set().union(*[m["files"] for t, m in old.items() if t != a.target])
                stale |= legacy[1]["files"] - set(plan.writes) - keep

    if not a.dry_run:
        for p, (content, mode) in plan.writes.items():
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(content)
            if mode is not None and os.name != "nt":
                p.chmod(mode)
        for p, body in plan.blocks.items():
            write_block(p, body)
        for p in stale:
            if p.exists():
                p.unlink()
        prune_empty_dirs({p.parent for p in stale}, root)
        if legacy is not None:
            legacy[1]["path"].unlink()
            prune_empty_dirs({p.parent for p in legacy[1]["files"]}, legacy[0])
        root.mkdir(parents=True, exist_ok=True)
        options = {"scope": "dest" if dest else scope, "skills": want if a.skills else None,
                   "no_deps": bool(a.no_deps), "with_related": bool(a.with_related),
                   "descriptions": a.descriptions}
        data = {"version": 3, "target": a.target, "source": source_commit(), "options": options,
                "files": sorted(rel_to_root(p, root) for p in plan.writes),
                "blocks": sorted(rel_to_root(p, root) for p in plan.blocks)}
        manifest_path(root, a.target).write_text(json.dumps(data, indent=2), encoding="utf-8")
        if prev["path"] is not None and prev["path"].name == LEGACY_MANIFEST:
            prev["path"].unlink()

    verb = "Would write" if a.dry_run else "Wrote"
    print(f"{verb} {len(plan.writes)} files, {len(plan.blocks)} marked blocks -> {root}")
    for b in sorted(plan.blocks):
        print(f"  marked block in {b}")
    if stale:
        verb = "Would remove" if a.dry_run else "Removed"
        print(f"{verb} {len(stale)} file(s) left over from the previous install.")
    if legacy is not None:
        print(f"Moved the earlier install from {legacy[0]} to {root}.")
    if conflicts:
        print(f"--force: overwrote {len(conflicts)} file(s) not installed by this tool."
              if not a.dry_run else f"--force: would overwrite {len(conflicts)} file(s).")
    if a.target not in NO_RELOAD_TARGETS:
        print("Start a NEW session so the agent reloads skills.")
    if any(n in HARDWARE_SKILLS for n in skills):
        print("Hardware skills included. Read rules/physical_robot_safety.md before real-robot use.")
    return 0


def cmd_uninstall(a) -> int:
    scope = resolve_scope(a)
    if scope is None:
        return 2
    dest = Path(a.dest).expanduser().resolve() if a.dest else None
    root = norm(TARGETS[a.target][0](Plan(), discover_skills(), scope, dest))
    manifests = load_manifests(root)
    mine = manifests.get(a.target)
    if mine is None:
        print(f"no manifest for target {a.target} in {root}; nothing to uninstall",
              file=sys.stderr)
        return 1
    rest = [m for t, m in manifests.items() if t != a.target]
    keep_files = set().union(*[m["files"] for m in rest])
    keep_blocks = set().union(*[m["blocks"] for m in rest])
    removed = 0
    for p in mine["files"] - keep_files:
        if p.exists():
            p.unlink()
            removed += 1
    blocks = 0
    for p in mine["blocks"] - keep_blocks:
        if p.exists():
            text = strip_block(p.read_text(encoding="utf-8")).strip()
            if text:
                p.write_text(text + "\n", encoding="utf-8")
            else:
                p.unlink()  # nothing but our block was in it
            blocks += 1
    mine["path"].unlink()
    prune_empty_dirs({p.parent for p in mine["files"]}, root)
    print(f"Removed {removed} files and {blocks} marked blocks.")
    shared = len(mine["files"] & keep_files)
    if shared:
        print(f"Kept {shared} file(s) still used by another installed target in {root}.")
    return 0


def cmd_status(a) -> int:
    """Report what is installed for the current project and user. Read-only."""
    dest = Path(a.dest).expanduser().resolve() if a.dest else None
    now, found = source_commit(), 0
    for target, scope, root, m in found_installs(a.target, dest):
        found += 1
        skills = sorted({p.parent.name for p in m["files"] if p.name == "SKILL.md"}
                        | {p.name[len("orp-skill-"):-3] for p in m["files"]
                           if p.name.startswith("orp-skill-")})
        missing = sum(1 for p in m["files"] if not p.exists())
        src = m["source"] or "unknown"
        age = "" if not now or not m["source"] else (
            " (current)" if m["source"] == now else f" (this checkout is {now}; run `orp.py update`)")
        print(f"{target} [{scope}] {root}")
        print(f"  {len(skills)} skills, {len(m['files'])} files, source {src}{age}")
        if missing:
            print(f"  WARNING: {missing} installed file(s) are missing; `orp.py update` repairs it")
        if a.verbose:
            print("  " + ", ".join(skills))
    if not found:
        print("Nothing installed here" + (f" for target {a.target}." if a.target else "."))
    return 0


def found_installs(target: str | None, dest: Path | None, only_scope: str | None = None):
    """(target, scope, root, manifest) for every install this tool can see from here."""
    for t in ([target] if target else list(TARGETS)):
        for scope in (("dest",) if dest else TARGETS[t][2]):
            if only_scope and scope != only_scope:
                continue
            root = norm(TARGETS[t][0](Plan(), {}, scope, dest))
            m = load_manifests(root).get(t)
            if m is not None:
                yield t, scope, root, m


def recorded_options(m: dict) -> dict:
    """Install options for an update. Manifests from before options were
    recorded are read from what is installed: if every non-MuJoCo skill of
    that time is present it was a full install, otherwise the same subset."""
    if m.get("options"):
        return m["options"]
    names = {p.parent.name for p in m["files"] if p.name == "SKILL.md"} | \
            {p.name[len("orp-skill-"):-3] for p in m["files"] if p.name.startswith("orp-skill-")}
    available = set(discover_skills())
    base = available - official_mujoco_skills()
    full = base <= names
    return {"skills": None if full else sorted(names & available), "no_deps": False,
            "with_related": False, "descriptions": None}


def cmd_update(a) -> int:
    """Reinstall everything found here from this checkout, with the options it
    was installed with, so new skills, fixes and files reach every install."""
    dest = Path(a.dest).expanduser().resolve() if a.dest else None
    worst, n = 0, 0
    for target, scope, root, m in list(found_installs(a.target, dest, a.scope)):
        opts = recorded_options(m)
        n += 1
        print(f"== {target} [{scope}] {root}")
        ns = argparse.Namespace(
            target=target, scope=None if scope == "dest" else scope,
            dest=str(dest) if dest else None,
            skills=",".join(opts["skills"]) if opts.get("skills") else None,
            no_deps=opts.get("no_deps", False), with_related=opts.get("with_related", False),
            descriptions=opts.get("descriptions"), force=False, dry_run=a.dry_run)
        worst = max(worst, cmd_install(ns))
    if not n:
        print("Nothing installed here to update" + (f" for target {a.target}." if a.target else "."))
    return worst


def cmd_list(_a) -> int:
    print("Targets:")
    for k, (_, d, scopes) in TARGETS.items():
        print(f"  {k:12} {d}  [scope: {', '.join(scopes)}]")
    print("\nSkills:")
    official = official_mujoco_skills()
    for n in discover_skills():
        tag = ("  [hardware]" if n in HARDWARE_SKILLS else "") + \
              ("  [official MuJoCo]" if n in official else "")
        print(f"  {n}{tag}")
    return 0


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="orp", description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("list").set_defaults(fn=cmd_list)
    for name, fn in (("install", cmd_install), ("uninstall", cmd_uninstall)):
        sp = sub.add_parser(name)
        sp.add_argument("--target", required=True, choices=sorted(TARGETS))
        sp.add_argument("--scope", choices=["user", "project"],
                        help="default: project where supported (see `list`)")
        sp.add_argument("--dest", help="override install root")
        if name == "install":
            sp.add_argument("--skills", help="comma-separated subset; skills whose scripts "
                            "or files the selection uses are added")
            sp.add_argument("--with-related", action="store_true",
                            help="with --skills: also add skills the selection only links to")
            sp.add_argument("--no-deps", action="store_true",
                            help="with --skills: install exactly the named skills")
            sp.add_argument("--descriptions", choices=["full", "short"],
                            help="skill descriptions to install: upstream's full text, or the "
                            "compact ones in adapters/short_descriptions.json (default: short "
                            "for codex and gemini, full elsewhere)")
            sp.add_argument("--force", action="store_true",
                            help="overwrite existing files this tool did not install")
            sp.add_argument("--dry-run", action="store_true")
        sp.set_defaults(fn=fn)
    sp = sub.add_parser("update", help="reinstall what is installed here, with its options")
    sp.add_argument("--target", choices=sorted(TARGETS))
    sp.add_argument("--scope", choices=["user", "project"], help="only this scope (default: both)")
    sp.add_argument("--dest", help="update the install in this root")
    sp.add_argument("--dry-run", action="store_true")
    sp.set_defaults(fn=cmd_update)
    sp = sub.add_parser("status", help="show what is installed (read-only)")
    sp.add_argument("--target", choices=sorted(TARGETS))
    sp.add_argument("--dest", help="look in this install root")
    sp.add_argument("-v", "--verbose", action="store_true", help="list skill names")
    sp.set_defaults(fn=cmd_status)
    a = p.parse_args(argv)
    return a.fn(a)


if __name__ == "__main__":
    sys.exit(main())
