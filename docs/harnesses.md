# Harness notes

All skills are `SKILL.md` directories (YAML frontmatter `name` + `description`,
Markdown body, optional `scripts/` and `references/`). Every supported harness
except ChatGPT loads that format natively, so the installer copies the
directories into the place each harness scans. The `agents-md` target is the
fallback for tools with no skill loader: it copies to `orp/` and writes a skill
index into `AGENTS.md`.

## Where things go

| Target | Project scope | User scope |
|---|---|---|
| `claude` | `.claude/skills`, block in `CLAUDE.md` | `~/.claude/skills`, block in `~/.claude/CLAUDE.md` |
| `codex` | `.agents/skills`, block in `AGENTS.md` | `~/.agents/skills`, block in `~/.codex/AGENTS.md` |
| `gemini` | `.agents/skills`, block in `GEMINI.md` | `~/.agents/skills`, block in `~/.gemini/GEMINI.md` |
| `cursor` | `.cursor/skills`, `.cursor/rules/orp-safety.mdc` | `~/.cursor/skills` |
| `windsurf` | `.windsurf/skills`, `.windsurf/rules/orp-safety.md` | `~/.codeium/windsurf/skills` |
| `cline` | `.cline/skills`, `.clinerules/orp-safety.md` | `~/.cline/skills` |
| `copilot` | `.github/skills`, block in `.github/copilot-instructions.md` | `~/.copilot/skills`, block in `~/.copilot/copilot-instructions.md` |
| `antigravity` | not supported | `~/.gemini/config/plugins/robotics` (upstream layout, sidecar included) |
| `agents-md` | `orp/`, index block in `AGENTS.md` | `~/orp`, `~/AGENTS.md` |
| `chatgpt` | `dist/chatgpt/` | not supported |

With `--dest DIR`, `DIR` takes the place of the dot-folder: skills go to
`DIR/skills` and the instruction or rule file goes inside `DIR`.

Other tools: **Roo Code**, **opencode** and **Zed** read `.agents/skills` (and
`~/.agents/skills`), so `--target codex` covers them. Roo Code's repository
was archived in May 2026; it still works but receives no updates.
Gemini CLI, Cursor and Copilot read `.agents/skills` as well, so one
`--target codex` project install serves several tools at once.

`codex` and `gemini` share the same `.agents/skills` copy. Gemini CLI reads
`.agents/skills` before `.gemini/skills`, and installing into both produced 19
"skill conflict" warnings in Gemini CLI 0.38. An install left in
`.gemini/skills` by an earlier version of this tool is moved on reinstall.

## What the installer changes in the copies

The Antigravity target copies the upstream files byte for byte. Every other
target makes three changes to the installed copies (never to this repo):

1. Rules live in a sibling `_orp_rules/` folder inside the skills folder, and
   links of the form `../../rules/<file>` are rewritten to point there.
2. Each `SKILL.md` gets a one-paragraph note after the frontmatter. For hardware
   skills it links the safety rule. For all skills it links `harness_notes.md`.
   This keeps the safety rule reachable in harnesses and scopes that have no
   always-loaded instruction file (for example Cursor at user scope).
3. `_orp_rules/harness_notes.md` is generated from
   [`adapters/harness_notes.md`](../adapters/harness_notes.md) with the real
   install paths filled in. It tells the agent what `$PLUGIN_DIR`, `$SKILL_DIR`,
   `<ArtifactDir>`, `run_command`, `BypassSandbox`, the aux pane and the
   `gemini-*` model names mean outside Antigravity.

## Installing a subset

`--skills a,b,c` installs the named skills plus the ones they **require**: a
skill is required when the selection imports or runs one of its scripts or
reads one of its files. A skill that is only linked as "see also" is **related**:
it is listed in the output and left out. `--with-related` installs those too,
and `--no-deps` installs exactly what was named.

| Selected | Required (added) | Related (listed only) |
|---|---|---|
| `blender-creation` | `mujoco-audit`, `mujoco-showcase-shot`, `mujoco-studio-sidecar` | |
| `fr3-duo-control` | `motion-planning`, `rgb-object-localization`, `visual-servoing` | |
| `mujoco-audit` | `mujoco-showcase-shot` | `blender-creation` |
| `pick-and-place` | `workspace-calibration` | `motion-planning`, `rgb-object-localization`, `visual-servoing` |
| `sim2real-iteration` | `sim2real-gauntlet` | |

In the installed copies, a link to a skill that is not part of the install is
replaced by plain text ending in "(skill `<name>` is not installed)", so the
agent is not sent to a file that does not exist. Skills that mention another
skill by name only, without a path, are not tracked.

## Keeping installs current

Each manifest records how it was installed (scope, the skills you named,
description style). `orp.py update` reinstalls every install it can see from
the current folder and the home directory with those options, after a
`git pull` of this repository. A subset install stays a subset, but picks up
skills its selection newly requires. Installs made before options were
recorded are treated as full installs if they contained every skill of that
time, and as the same subset otherwise. `orp.py status` shows the commit each
install came from and warns about missing files.

## Official MuJoCo skills

The eight `mujoco-*` skills from the MuJoCo repository are imported by
`tools/sync_mujoco_skills.py`, pinned to the commit in `upstream-mujoco.json`.
`python3 tools/sync_mujoco_skills.py --check` confirms the copies were not
edited since; `--ref <commit>` refreshes them. They install like every other
skill, except for `--target antigravity`, which skips them unless named with
`--skills` because Antigravity's marketplace MuJoCo plugin already has them.
Rechecked on 2026-11-30 with all 27 skills: Gemini CLI and opencode discover
27/27, and a Codex trigger run picks each of the eight for a request written
for it ([results](../evals/results/2026-11-30c/summary.md)).

## Known limits

- **Skill-list budgets.** Codex shortens every description evenly when the
  skill list is long. With 196 skills installed, each was cut to about 40
  characters; with only these 19, nothing was cut. The upstream descriptions
  put the trigger ("Use when ...") at the end, so a cut leaves only the opening
  words. `codex` and `gemini` therefore install the compact descriptions in
  [`adapters/short_descriptions.json`](../adapters/short_descriptions.json),
  whose first 40 characters name the robot or task on their own (2,600
  characters in total instead of about 8,000). Use `--descriptions full` to
  keep upstream's text, or `--descriptions short` for any other target. In a
  six-request test Codex picked the right skill with both, so the gain is in
  what survives a cut, not a measured change in accuracy.
- **Duplicates across scopes.** opencode also reads `~/.claude/skills`. If the
  `claude` target is installed at user scope and `codex` in a project, opencode
  sees both copies and may use either.
- **Name collisions.** Names such as `iteration` or `motion-planning` are
  generic. If you already have a skill folder with the same name, install stops
  and lists it. Rename yours, or pass `--force` to replace it.
- **`codex` and `agents-md` in one project** both write the marked block in
  `AGENTS.md`, and the later install wins. Use one of them.
- **Older harness versions** without skill support ignore the skills folder.
  Use `--target agents-md` there; Cursor, Windsurf, Cline and Copilot all read
  `AGENTS.md`.
- **Cursor, Windsurf and Cline at user scope** get skills only. Their global
  rules are not plain files in a stable place, so there is no always-on safety
  rule; the note inside each hardware `SKILL.md` carries it instead.
- **Windsurf** documentation now lives under Devin Desktop and calls
  `.windsurf/` legacy while still reading it. If a later version drops it, use
  `--target codex` (`.agents/skills`), which it also reads.
- **ChatGPT.** Custom GPTs take at most 20 knowledge files, so the bundle is 20
  flat files with the smallest skills merged into one. Projects on the free
  plan take 5 files; concatenate the bundle yourself there.
- **MuJoCo Studio.** The sidecar pane exists only in Antigravity. Elsewhere the
  agent starts `studiod.py` and gives you a localhost URL to open in a
  browser; see the check below. The viewer port listens on all network
  interfaces without a password (`mujoco` 4.0.1 hard-codes this), so it is
  visible to the local network while it runs.
- **Windows** is covered by CI (Python 3.13) for the installer and its tests, not
  for running the skills themselves; several skills assume POSIX shells.

## Verified and not verified

Verified here: the installer's own behavior via `tests/` (dry-run writes
nothing, idempotent marked blocks, exact uninstall, targets sharing a project,
no overwriting of foreign files, stale-file cleanup on reinstall, relative
links resolve in every layout, no machine paths in project files, frontmatter
within the Agent Skills spec limits), and a live Claude Code session.

Checked in the product on 2026-11-30, by installing into a scratch project
and reading the result back with each tool's own command (no model call):

| Tool | Command | Result |
|---|---|---|
| Codex CLI 0.165 | `codex debug prompt-input` | 19/19 skills listed from `.agents/skills`; full compact descriptions in a clean home, about 40 characters each with 196 skills installed |
| Gemini CLI 0.38 | `gemini skills list --all` | 19/19 discovered from `.agents/skills`, 0 conflicts (19 before the shared-folder change) |
| opencode | `opencode debug skill` | 19/19 discovered |

MuJoCo Studio outside Antigravity, checked on 2026-11-30 with `mujoco` 4.0.1
and Python 3.12 on macOS: installed `mujoco-studio-sidecar` with
`--target claude`, then followed `harness_notes.md`. `studiod.py
--workspace_dir=...` scaffolded the starter workspace; `/_studio/status`
reported `viewer_http_port`; the page at that port rendered the toy-drop
scene at 60 FPS with its control panel and no errors; editing
`sim_plugin.py` hot-reloaded the scene without restarting (a toy colour
change appeared in place); `/_studio/context?fresh=1` returned live
`qpos` and `qvel`. The viewer port answered from the machine's LAN address;
the control port did not.

Codex was also asked, through `codex exec` in a read-only sandbox, which
skill fits each of six requests (MJCF audit, Franka Duo homing, cube into
bowl, SO-101 calibration, wrist-camera alignment, perturbation stress test).
It answered correctly 6/6 with the compact descriptions and 6/6 with
upstream's.

Checked in source code on 2026-12-06, for the open-source loaders that were
not available as products on the test machine:

| Tool | Source | What it does |
|---|---|---|
| Cline | `apps/vscode/src/core/storage/skill-directories.ts`, `.../user-instructions/skills.ts` | scans `.clinerules/skills`, `.cline/skills`, `.claude/skills`, `.agents/skills` in the project and `~/.cline/skills`, `~/.agents/skills`; a global skill wins over a project one with the same name; folders without `SKILL.md` are skipped; a `name` that differs from the folder is rejected |
| Roo Code | `src/services/skills/SkillsManager.ts` | reads `.roo/skills` and `.agents/skills` (project and home); rejects a `name` that differs from the folder, an invalid name, or a description outside 1-1024 characters |
| Zed | `crates/agent_skills/agent_skills.rs` | reads `.agents/skills` (project and home); name at most 64 characters; description at most 1024; each `SKILL.md` at most 100 KB; all descriptions together at most 50 KB |

`tests/test_orp.py` checks every installed skill against these limits. Our
`_orp_rules` folder has no `SKILL.md`, so all three skip it.

Not verified here: any real robot, and Cursor, Windsurf and Copilot, whose
loaders are closed source and which were not available on the test machine. Install paths were taken from vendor documentation in
November 2026:

- Codex: <https://learn.chatgpt.com/docs/build-skills>
- Gemini CLI: <https://geminicli.com/docs/cli/skills/>
- Cursor: <https://cursor.com/docs/context/skills>, <https://cursor.com/docs/context/rules>
- Windsurf: <https://docs.devin.ai/desktop/cascade/skills>
- Cline: <https://docs.cline.bot/features/skills>
- Roo Code: <https://roocodeinc.github.io/Roo-Code/features/skills>
- Copilot: <https://code.visualstudio.com/docs/copilot/customization/agent-skills>
- opencode: <https://opencode.ai/docs/skills/>
- Zed: <https://zed.dev/docs/ai/skills>
- Agent Skills spec: <https://agentskills.io/specification>
- ChatGPT knowledge limits: <https://help.openai.com/en/articles/8843948-knowledge-in-gpts>

## Adding a harness

Add a `native_target(...)` entry (or a `t_<name>(plan, skills, scope, dest)`
function) to `tools/orp.py`, register it in `TARGETS` with its supported
scopes, and extend `tests/test_orp.py` (the all-targets test picks it up).
