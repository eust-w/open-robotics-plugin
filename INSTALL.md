# Install guide for coding agents

You are a coding agent and your user asked you to install the
open-robotics-plugin robotics skills. Follow these steps in order. They only
copy files; nothing here moves a robot.

## 1. Pick your target

Use the row for the tool you are running in. If the user named a different
tool, use theirs.

| You are | `--target` |
|---|---|
| Claude Code | `claude` |
| OpenAI Codex CLI | `codex` |
| Gemini CLI | `gemini` (shares `.agents/skills` with `codex`) |
| Cursor | `cursor` |
| Windsurf | `windsurf` |
| Cline | `cline` |
| GitHub Copilot (VS Code agent mode, Copilot CLI, coding agent) | `copilot` |
| Roo Code, opencode, Zed | `codex` (they read `.agents/skills`) |
| Google Antigravity | `antigravity` (user scope only) |
| Another agent that reads `AGENTS.md` but has no skill loader | `agents-md` |

If you cannot tell which tool you are, ask the user. Do not guess.

## 2. Pick the scope

- `--scope project`: only the project that is open now. Files go into the
  project folder and can be committed. This is the default.
- `--scope user`: every project on this machine. Files go into the user's
  home directory.

If the user did not say which, ask once. If you cannot ask, use `project`.

## 3. Get the installer

It needs `git` and Python 3.9 or newer, and no other packages.

```bash
ORP_HOME="${ORP_HOME:-$HOME/.local/share/open-robotics-plugin}"
if [ -d "$ORP_HOME/.git" ]; then git -C "$ORP_HOME" pull --ff-only; else git clone --depth 1 https://github.com/eust-w/open-robotics-plugin "$ORP_HOME"; fi
```

On Windows use `%LOCALAPPDATA%\open-robotics-plugin` and `python` in place of
`python3`. Keep the clone: the user needs it to update or uninstall.

## 4. Preview, then install

Run these from the **project root** (project scope resolves paths from the
current directory). Replace `TARGET` and `SCOPE`.

```bash
python3 "$ORP_HOME/tools/orp.py" install --target TARGET --scope SCOPE --dry-run
python3 "$ORP_HOME/tools/orp.py" install --target TARGET --scope SCOPE
```

To install only some skills, add `--skills a,b,c`. Skills whose scripts they
use are added for you. The output also lists related skills that were left
out; mention them to the user, and add `--with-related` if they want them. `python3 "$ORP_HOME/tools/orp.py" list` shows the names.

If the install exits with code 3, it found files it did not create (for
example the user's own skill with the same name) and wrote nothing. Show the
user the listed files and let them decide. **Do not add `--force` unless the
user tells you to.**

## 5. Check and report

```bash
python3 "$ORP_HOME/tools/orp.py" status --target TARGET -v
```

Then tell the user:

- which target and scope you installed, and the folder it went to;
- which shared instruction file got a marked `open-robotics-plugin` block, if
  any (the install output names it);
- that they must **start a new session** before the skills are available;
- that skills marked `[hardware]` in `list` can move a real robot, and that
  the safety rule installed with them requires the user to be present with an
  emergency stop in reach.

Do not start any robot, simulation or skill as part of installing.

## Update or remove later

Run these from the project root, like the install.

```bash
git -C "$ORP_HOME" pull --ff-only && python3 "$ORP_HOME/tools/orp.py" update --dry-run
git -C "$ORP_HOME" pull --ff-only && python3 "$ORP_HOME/tools/orp.py" update
python3 "$ORP_HOME/tools/orp.py" uninstall --target TARGET --scope SCOPE
```

`update` finds every install visible from here (this project and the user's
home), and reinstalls each one with the options it was installed with: the
same skill subset, description style and scope. Add `--target` or `--scope`
to limit it. Show the user the dry run first. Uninstall removes only the
files this tool installed and its marked block.
