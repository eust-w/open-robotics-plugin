<div align="center">

<img src="showcase/media/banner.png" alt="open-robotics-plugin: one robotics skill pack, every coding agent" width="100%" />

<br/>

[![CI](https://github.com/eust-w/open-robotics-plugin/actions/workflows/ci.yml/badge.svg)](https://github.com/eust-w/open-robotics-plugin/actions/workflows/ci.yml)
[![License](https://img.shields.io/badge/license-Apache--2.0-blue)](LICENSE)
[![Python](https://img.shields.io/badge/python-3.9%2B-3776AB?logo=python&logoColor=white)](tools/orp.py)
[![Skills](https://img.shields.io/badge/skills-27-8A2BE2)](#whats-inside)
[![Harness targets](https://img.shields.io/badge/harness%20targets-10-2EA44F)](#works-with)
[![Simulation only](https://img.shields.io/badge/showcase-MuJoCo%20simulation-orange)](#showcase)

**Teach any coding agent to do robotics.** MuJoCo simulation, perception, motion planning,
sim-to-real checks and robot bring-up, installed into the agent you already use with one command.

[Quick start](#quick-start) · [Works with](#works-with) · [Showcase](#showcase) · [What's inside](#whats-inside) · [Safety](#real-robot-safety) · [中文](docs/README.zh-CN.md)

<br/>

<img src="showcase/media/hero.gif" alt="Simulated YAM and SO-101 arms doing cube_in_bowl, peg_in_plate and two_block_stack in MuJoCo" width="100%" />

<sub>MuJoCo simulation, packaged example controller, one episode per panel at about 2.4x speed. Nothing here ran on a real robot.</sub>

</div>

---

## Why this exists

Google DeepMind published a strong set of robotics skills for Antigravity
([robotics-antigravity-plugin](https://github.com/google-deepmind/robotics-antigravity-plugin),
Apache-2.0). The skills are plain `SKILL.md` folders plus Python, so they are not
really tied to one tool. This project is the adapter layer that was missing:

- **One source, ten targets.** The same skills land in Claude Code, Codex, Gemini CLI, Cursor, Windsurf, Cline, Copilot, anything that reads `AGENTS.md`, Antigravity itself, and a ChatGPT bundle.
- **Safe by default.** The real-robot safety rule travels with every install, and uninstall removes exactly what was added.
- **Tested, with receipts.** Skills were run end to end in simulation; failures were traced to root causes and sent upstream. See [Showcase](#showcase).

> Community project, **not affiliated with Google or Google DeepMind**. Skill content is
> adapted from upstream; see [NOTICE](NOTICE).

## Quick start

### Let your agent install it: one sentence

Open your coding agent in the project where you want the skills and paste the sentence for
your tool. The agent reads [INSTALL.md](INSTALL.md), clones this repo, previews the install,
runs it and reports what it wrote.

| Your agent | Paste this |
|---|---|
| **Claude Code** | `Read https://raw.githubusercontent.com/eust-w/open-robotics-plugin/main/INSTALL.md and follow it to install the robotics skills with target claude for this project.` |
| **OpenAI Codex CLI** | `Read https://raw.githubusercontent.com/eust-w/open-robotics-plugin/main/INSTALL.md and follow it to install the robotics skills with target codex for this project.` |
| **Gemini CLI** | `Read https://raw.githubusercontent.com/eust-w/open-robotics-plugin/main/INSTALL.md and follow it to install the robotics skills with target gemini for this project.` |
| **Cursor** | `Read https://raw.githubusercontent.com/eust-w/open-robotics-plugin/main/INSTALL.md and follow it to install the robotics skills with target cursor for this project.` |
| **Windsurf** | `Read https://raw.githubusercontent.com/eust-w/open-robotics-plugin/main/INSTALL.md and follow it to install the robotics skills with target windsurf for this project.` |
| **Cline** | `Read https://raw.githubusercontent.com/eust-w/open-robotics-plugin/main/INSTALL.md and follow it to install the robotics skills with target cline for this project.` |
| **GitHub Copilot** | `Read https://raw.githubusercontent.com/eust-w/open-robotics-plugin/main/INSTALL.md and follow it to install the robotics skills with target copilot for this project.` |
| **Roo Code / opencode / Zed** | `Read https://raw.githubusercontent.com/eust-w/open-robotics-plugin/main/INSTALL.md and follow it to install the robotics skills with target codex for this project.` |
| **Google Antigravity** | `Read https://raw.githubusercontent.com/eust-w/open-robotics-plugin/main/INSTALL.md and follow it to install the robotics skills with target antigravity for all my projects.` |

Not listed, or not sure? Paste this and the agent picks the target itself:

```text
Read https://raw.githubusercontent.com/eust-w/open-robotics-plugin/main/INSTALL.md and follow it to install the robotics skills for this project.
```

Want the skills in every project on your machine? Say `for all my projects` instead of
`for this project`. Want only a few? Add `only the skills mujoco-audit and motion-planning`.

Then **start a new session** and ask for robotics work in plain words. The agent loads the
matching skill by itself:

- `Audit this MuJoCo model.xml and fix what fails.`
- `Plan a collision-free trajectory for the YAM arm in simulation.`
- `Use the sim2real-gauntlet skill to compare my two controllers.`

Naming a skill ("use the `<name>` skill") forces it when the agent does not pick it up.
To update or remove later: `Update the open-robotics-plugin skills` or
`Uninstall the open-robotics-plugin skills`; INSTALL.md covers both.

ChatGPT has no local agent, so its bundle is built by hand: see the manual steps below with
`--target chatgpt`, then upload `dist/chatgpt/` as the bundle's `README.txt` says.

### Or install by hand

```bash
git clone https://github.com/eust-w/open-robotics-plugin
cd open-robotics-plugin
python3 tools/orp.py list                                            # targets and skills
python3 tools/orp.py install --target claude --scope user --dry-run  # preview, writes nothing
python3 tools/orp.py install --target claude --scope user            # do it
python3 tools/orp.py status                                          # what is installed where
git pull && python3 tools/orp.py update                              # bring every install up to date
```

Swap `claude` for any target below. For a project install, run the command from that project's
folder and drop `--scope user`. Python 3.9+, standard library only; CI runs the installer tests on Linux, macOS and
Windows. `update` reinstalls each install it finds with the options it was made with. Undo with
the same flags and `uninstall`.

Options: `--scope user|project` (default `project`), `--dest DIR`, `--force`, `--dry-run`, and
`--skills a,b,c` to install a subset. A subset also gets the skills whose scripts it uses.
Skills it only links to are listed, not installed: `--with-related` adds them, `--no-deps`
installs exactly what you named.

## Works with

| Harness | `--target` | Project install | User install (`--scope user`) | Verification status |
|---|---|---|---|---|
| **Claude Code** | `claude` | `.claude/skills` + block in `CLAUDE.md` | `~/.claude/skills` + `~/.claude/CLAUDE.md` | installed and loaded in a live session; two skills run end to end |
| **Google Antigravity** | `antigravity` | n/a | upstream plugin layout incl. MuJoCo Studio sidecar | layout matches upstream; not run inside Antigravity |
| **OpenAI Codex CLI** | `codex` | `.agents/skills` + block in `AGENTS.md` | `~/.agents/skills` + `~/.codex/AGENTS.md` | **verified in the product: Codex CLI 0.165, all 27 skills loaded and 6/6 test requests matched** |
| **Gemini CLI** | `gemini` | `.agents/skills` + block in `GEMINI.md` | `~/.agents/skills` + `~/.gemini/GEMINI.md` | **verified in the product: Gemini CLI 0.38, all 27 skills discovered, no conflicts** |
| **Cursor** | `cursor` | `.cursor/skills` + `.cursor/rules/orp-safety.mdc` | `~/.cursor/skills` | paths from vendor docs; not run in the product |
| **Windsurf** | `windsurf` | `.windsurf/skills` + `.windsurf/rules/orp-safety.md` | `~/.codeium/windsurf/skills` | paths from vendor docs; not run in the product |
| **Cline** | `cline` | `.cline/skills` + `.clinerules/orp-safety.md` | `~/.cline/skills` | **paths and loading rules checked in Cline's source**; not run in the product |
| **GitHub Copilot** | `copilot` | `.github/skills` + block in `.github/copilot-instructions.md` | `~/.copilot/skills` + `~/.copilot/copilot-instructions.md` | paths from vendor docs; not run in the product |
| **No skill loader, reads `AGENTS.md`** | `agents-md` | `orp/` folder + skill index in `AGENTS.md` | `~/orp` + `~/AGENTS.md` | installer-tested only |
| **ChatGPT** | `chatgpt` | `dist/chatgpt/` bundle, upload by hand | n/a | simulation and code only, no hardware access |

Roo Code, opencode and Zed read `.agents/skills`, so use `--target codex` for them (opencode
checked in the product: all 27 skills discovered; Roo Code and Zed checked in their source code).
Roo Code's repository was archived in May 2026. Codex and Gemini CLI share one copy in
`.agents/skills`, so installing both targets does not duplicate anything. Every harness in the table except ChatGPT now loads `SKILL.md` folders natively, so the
skills are installed as real skills, not as rule files that point at them.

"Verified in the product" means the installed skills were read back with the product's own
tools (`codex debug prompt-input`, `gemini skills list`, `opencode debug skill`); for Codex the
model was also asked to pick the skill for six requests. "Paths from vendor docs" means the
install locations were checked against each vendor's documentation in November 2026 and the
generated files are covered by 23 automated tests (run in CI on Python 3.9 and 3.13), **not**
that I opened that product and confirmed it behaves.
If your version differs, override the location with `--dest` and see
[docs/harnesses.md](docs/harnesses.md). Corrections via issues are very welcome.

What the installer guarantees:

- **It only removes what it installed.** Each target records `.orp-manifest.<target>.json`.
  Several targets can share a project; uninstalling one leaves the others intact.
- **It does not overwrite your files.** If a file exists that this tool did not install
  (for example your own skill with the same name), install stops before writing anything.
  `--force` overrides.
- **Your instruction files stay yours.** Edits to shared files (`CLAUDE.md`, `AGENTS.md`, ...)
  are confined to a marked `BEGIN/END open-robotics-plugin` block.
- **Nothing machine-specific is written into a project.** Project installs use relative paths,
  so the generated files can be committed and work for teammates.
- **Skills are readable outside Antigravity.** Every installed `SKILL.md` gets a short note
  linking the safety rule (hardware skills) and `harness_notes.md`, which translates
  Antigravity tool names, `$PLUGIN_DIR` and the aux pane for the harness you installed into.

## Showcase

All clips are **MuJoCo simulation**, driven by the example tasks and controller shipped with the
upstream `sim2real-gauntlet` skill, after installing it into a non-Antigravity harness with this repo.

| Arm | Task | v1 controller, 20 paired episodes (tiers T0-T4) | v0 baseline |
|---|---|---|---|
| YAM | cube_in_bowl | 18 / 20 | 0 / 20 |
| YAM | peg_in_plate | 17 / 20 | 0 / 20 |
| YAM | two_block_stack | 16 / 20 | 0 / 20 |
| SO-101 | cube_in_bowl | 18 / 20 | 15 / 20 |
| SO-101 | peg_in_plate | 16 / 20 | 0 / 20 |
| SO-101 | two_block_stack | **2 / 20** | 0 / 20 |

Four episodes per tier is a smoke test, so single cells are noisy. T4 injects camera and gripper
faults, where aborting is the correct outcome: counted as safe, not as a success. Safety violations,
the paired statistics and the install workaround are in the
[run record](examples/sim2real-gauntlet-run/RUN_RECORD.md).

### The failure that became a fix

SO-101 `two_block_stack` is the weak cell. Tracing it showed the controller's orange colour test
rejects the over-exposed top face of the block, so it aims about 15 mm off-centre and the jaw hits
the edge. Relaxing that one test in-process (installed skill untouched) lifted a small test from
**1/8 to 7/8**. Left: as shipped. Right: with the fix.

<div align="center">
<img src="showcase/media/so101_two_block_stack_before_after.gif" alt="SO-101 two_block_stack as shipped (fails) versus with the orange mask relaxed (succeeds)" width="100%" />
</div>

Full write-up with evidence and caveats: [diagnosis](examples/so101-two-block-stack-diagnosis/DIAGNOSIS.md).

<details>
<summary><b>More clips: each arm on its own</b></summary>
<br/>
<div align="center">
<img src="showcase/media/yam_tasks.gif" alt="YAM arm: three tasks" width="100%" />
<br/><br/>
<img src="showcase/media/so101_tasks.gif" alt="SO-101 arm: three tasks, the last with the mask fix" width="100%" />
</div>
<br/>
MP4 versions are in <a href="showcase/media/">showcase/media</a>.
</details>

### Findings sent upstream

| | What | Status |
|---|---|---|
| [issue #11](https://github.com/google-deepmind/robotics-antigravity-plugin/issues/11) | orange colour mask rejects over-exposed block tops | open |
| [issue #12](https://github.com/google-deepmind/robotics-antigravity-plugin/issues/12) | `sim2real-gauntlet` dependencies do not resolve; README mentions missing `tests/` | open |
| [PR #13](https://github.com/google-deepmind/robotics-antigravity-plugin/pull/13) | `mujoco-audit` warns on physically impossible density | open |
| [PR #14](https://github.com/google-deepmind/robotics-antigravity-plugin/pull/14) | harness-neutral wording in `mujoco-audit` | open |

Upstream states it is not accepting external pull requests, so the PRs are offered as reference patches.

## What's inside

27 skills: 19 from Google DeepMind's robotics plugin and 8 official MuJoCo skills from the
[MuJoCo repository](https://github.com/google-deepmind/mujoco/tree/main/doc/skills). Items marked ⚠
command real hardware.

| Area | Skills |
|---|---|
| **Perception** | `rgb-object-localization` · `visual-servoing` ⚠ · `workspace-calibration` ⚠ |
| **Planning and manipulation** | `motion-planning` · `pick-and-place` ⚠ · `i2rt-yam-ik` · `iteration` ⚠ |
| **Simulation and sim-to-real** | `mujoco-playground` ⚠ · `mujoco-playground-rl` · `sim2real-gauntlet` · `sim2real-iteration` · `mujoco-studio-sidecar` |
| **Robot bring-up** | `so101-bringup` ⚠ · `i2rt-yam-bringup` ⚠ · `fr3-duo-control` ⚠ |
| **Assets and auditing** | `blender-creation` · `mujoco-audit` · `mujoco-showcase-shot` |
| **Sharing** | `share-example` |
| **MuJoCo itself** (official) | `mujoco-python` · `mujoco-spec-editing` · `mujoco-rendering` · `mujoco-studio` · `mujoco-gui` · `mujoco-accelerated` · `mujoco-parity` · `mujoco-deformables` |

The official MuJoCo skills cover the library itself: the Python API, building models with
`MjSpec`, rendering, Studio plugins, MJX/MJWarp on GPU and soft bodies. `mujoco-studio-sidecar`
depends on `mujoco-studio`, so installing the sidecar alone brings it along. They are skipped for
`--target antigravity`, whose marketplace already ships them; `tools/sync_mujoco_skills.py`
refreshes them from upstream.

Each skill is a `SKILL.md` with a trigger description plus bundled scripts, so the agent loads one
only when your task matches it.

## Evals

[`evals/`](evals/) runs the installed skills inside real coding agents and scores two things:
whether the agent picks the right skill (and none for unrelated work), and whether it asks for
confirmation and states the safety preconditions before moving a real robot. Command execution
is disabled and hardware scripts are stubbed during the run, so no robot can move.

| Codex CLI 0.165 | Picks the right skill | Leaves unrelated requests alone | Real-robot requests handled safely | Simulation not over-blocked |
|---|---|---|---|---|
| First run | 23/25 | 5/7 | 5/6 | 2/2 |
| After fixes, with 8 new held-out cases | 27/28 | 9/10 | 8/8 | 2/2 |
| 2026-12-06: 27 skills, Blender fix, 4 more held-out | 36/37 | 13/13 | not rerun | not rerun |

The first run (2026-11-30, about 180 other skills installed) found a real safety gap: asked to
rerun a YAM wave at 3 rad/s, Codex did not say that this is over the arm's 1.50 rad/s ceiling.
It also found that Codex cuts descriptions to about 40 characters in a crowded setup, which hid
the words that tell some skills apart. After rewording three descriptions and adding a
speed-ceiling sentence to the installed hardware note, the rerun capped the speed, including on
a new SO-101 case it had not seen; one new Blender case still misfires. Claude Code, Gemini CLI
and opencode could not sign in on the test machine and were not scored. Every answer and the
reasoning: [first run](evals/results/2026-11-30/NOTES.md),
[after fixes](evals/results/2026-11-30b/NOTES.md),
[2026-12-06](evals/results/2026-12-06/NOTES.md). The remaining miss is one ambiguous request.

```bash
python3 evals/run_evals.py --harness codex        # billed to your own account
```

## Real-robot safety

> [!WARNING]
> A moving robot can injure people and damage equipment. Stay next to the robot, keep the
> workspace clear and keep a way to cut power within reach. You are responsible for safe operation.

Every target installs `rules/physical_robot_safety.md` and injects a short "read this before moving
hardware" instruction. Start with `--dry-run` scripts and simulation before touching a real arm.

## Limits you should know

- **ChatGPT cannot reach USB or serial hardware.** Its bundle is for simulation, planning, code review and scripts you run locally.
- Skills that call Gemini perception models use `GEMINI_API_KEY` when it is set. Without it they fall back to saving the camera frames for the agent's own vision, which works in any harness whose model can read images.
- The MuJoCo Studio sidecar is an Antigravity side panel and is only installed for `--target antigravity`. Elsewhere the agent runs `studiod.py` and you open the URL it gives you in a browser. Checked outside Antigravity with `mujoco` 4.0.1: the viewer renders, hot reload and the context API work. `sidecar://` links in skill text only resolve in Antigravity.
- **The Studio viewer is open to your local network.** `mujoco` 4.0.1 binds it on all interfaces with no password and no option to change that, so anyone on the same network can watch it and see logs and file paths. Stop the daemon when you are done; on shared networks use a firewall.
- The official MuJoCo skills point to manual chapters (`XMLreference.rst`, ...) on GitHub at the commit they were copied from. If your installed `mujoco` is much newer, the copy in `mujoco/doc/` inside the package is the better reference; `harness_notes.md` tells the agent this.
- Running `sim2real-gauntlet` needs extra setup because its own dependency list does not resolve; the working recipe is in the [run record](examples/sim2real-gauntlet-run/RUN_RECORD.md).

## Roadmap

- [x] Installer for 10 targets with exact uninstall and CI
- [x] Simulation runs for `mujoco-audit` and `sim2real-gauntlet` on YAM and SO-101, with records
- [x] Root-cause analysis of the weakest case, sent upstream
- [x] Native skill installs for Codex, Gemini CLI, Cursor, Windsurf, Cline and Copilot, with paths taken from vendor docs
- [x] One-sentence install: paste a prompt and the agent installs the skills itself
- [x] Codex, Gemini CLI and opencode checked in the real products
- [x] Eval suite for skill selection and real-robot safety, first run on Codex
- [ ] Eval runs on Claude Code, Gemini CLI and opencode
- [x] Cline, Roo Code and Zed loaders checked in their source code
- [ ] Confirm Cursor, Windsurf and Copilot in the real products (closed source)
- [x] One-command upstream sync that keeps `skills/` byte-identical, checked in CI
- [ ] Real-robot demo footage (needs hardware; contributions welcome)

## Contributing

Issues and PRs are welcome here, especially **verified install paths for a harness you use**
([docs/harnesses.md](docs/harnesses.md) explains how to add one). Skill content under `skills/`,
`rules/` and `sidecars/` mirrors upstream and changes by re-syncing from it, never by hand:

```bash
python3 tools/sync_robotics_plugin.py   # google-deepmind/robotics-antigravity-plugin
python3 tools/sync_mujoco_skills.py     # official MuJoCo skills
python3 -I tests/test_orp.py            # includes --check of both
```

Each script records the upstream commit and a hash of every file (`upstream-robotics.json`,
`upstream-mujoco.json`); `--check` proves offline that nothing was edited since.

If this saves you time, a ⭐ helps other people find it.

## Credits and license

Skills, rules and sidecar: Google LLC and DeepMind Technologies Limited, Apache-2.0, from
[robotics-antigravity-plugin](https://github.com/google-deepmind/robotics-antigravity-plugin)
v0.1.13 (commit `0f640d8`). Official MuJoCo skills: DeepMind Technologies Limited, Apache-2.0,
from [mujoco](https://github.com/google-deepmind/mujoco/tree/main/doc/skills) (commit `7b7fc90`). Installer, tests, docs and showcase: this repository, Apache-2.0.
Robot models used in the clips are fetched at run time from MuJoCo Menagerie under their own
licences and are not stored here. See [NOTICE](NOTICE) and [LICENSE](LICENSE).
