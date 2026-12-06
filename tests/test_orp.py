import json, shutil, os, re, subprocess, sys, tempfile, unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
ORP = REPO / "tools" / "orp.py"
sys.path.insert(0, str(REPO / "tools"))
import orp  # noqa: E402


def run(*args, cwd=None):
    return subprocess.run([sys.executable, "-I", str(ORP), *args], capture_output=True, text=True, cwd=cwd)


def files(root):
    return sorted(p.relative_to(root).as_posix() for p in Path(root).rglob("*") if p.is_file())


def md_links(root: Path):
    bad = []
    for f in root.rglob("*.md"):
        for m in re.finditer(r"\]\(([^)#\s]+)(?:#[^)]*)?\)", f.read_text(encoding="utf-8")):
            l = m.group(1)
            if "://" in l or l.startswith("mailto:"):
                continue
            if not (f.parent / l).resolve().exists():
                bad.append((str(f.relative_to(root)), l))
    return bad


class T(unittest.TestCase):
    def test_discover(self):
        s = orp.discover_skills()
        self.assertGreaterEqual(len(s), 17)
        for n, v in s.items():
            self.assertTrue(v["description"], n)

    def test_all_targets_dry_and_real(self):
        for t in orp.TARGETS:
            with tempfile.TemporaryDirectory() as d:
                r = run("install", "--target", t, "--dest", d, "--dry-run")
                self.assertEqual(r.returncode, 0, (t, r.stderr))
                self.assertEqual(list(Path(d).iterdir()), [], t)
                r = run("install", "--target", t, "--dest", d)
                self.assertEqual(r.returncode, 0, (t, r.stderr))
                self.assertTrue(any(Path(d).rglob("*")), t)

    def test_claude_links_resolve_and_uninstall(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(run("install", "--target", "claude", "--dest", d).returncode, 0)
            sk = Path(d) / "skills"
            # rules links must resolve for hardware skills
            for n in ("pick-and-place", "so101-bringup", "i2rt-yam-bringup", "workspace-calibration"):
                txt = (sk / n / "SKILL.md").read_text(encoding="utf-8")
                self.assertNotIn("../../rules/", txt, n)
                self.assertIn("../_orp_rules/" + orp.SAFETY_RULE, txt, n)
            self.assertTrue((sk / orp.RULES_DIR_NAME / orp.SAFETY_RULE).exists())
            self.assertEqual(md_links(sk), [])  # every relative link, not just rules
            self.assertIn(orp.NOTES_NAME, (Path(d) / "CLAUDE.md").read_text(encoding="utf-8"))
            self.assertTrue((sk / orp.RULES_DIR_NAME / orp.NOTES_NAME).exists())
            self.assertEqual(run("uninstall", "--target", "claude", "--dest", d).returncode, 0)
            self.assertFalse(any(p.is_file() for p in Path(d).rglob("*")))

    def test_marked_block_idempotent_and_preserves_user_text(self):
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / "AGENTS.md"
            f.write_text("# mine\nkeep me\n", encoding="utf-8")
            for _ in range(2):
                self.assertEqual(run("install", "--target", "agents-md", "--dest", d).returncode, 0)
            t = f.read_text(encoding="utf-8")
            self.assertEqual(t.count(orp.BEGIN), 1)
            self.assertIn("keep me", t)
            self.assertIn("physical_robot_safety.md", t)
            run("uninstall", "--target", "agents-md", "--dest", d)
            self.assertEqual(f.read_text(encoding="utf-8").strip(), "# mine\nkeep me")

    def test_chatgpt_instruction_limit(self):
        with tempfile.TemporaryDirectory() as d:
            run("install", "--target", "chatgpt", "--dest", d)
            root = Path(d) / "chatgpt"
            instr = (root / "instructions.md").read_text(encoding="utf-8")
            self.assertLess(len(instr), 8000)
            self.assertIn("ENVIRONMENT NOTE", instr)
            for n in orp.discover_skills():
                self.assertIn(f"`{n}`", instr)
            know = list((root / "knowledge").iterdir())
            self.assertTrue(all(k.is_file() for k in know))  # uploads are flat
            self.assertLessEqual(len(know), orp.CHATGPT_KNOWLEDGE_MAX_FILES)
            text = "".join(k.read_text(encoding="utf-8") for k in know)
            for n in orp.discover_skills():
                self.assertIn(f"# SKILL: {n}\n", text)
            self.assertIn("# RULE: " + orp.SAFETY_RULE, text)

    def test_antigravity_keeps_upstream_layout(self):
        with tempfile.TemporaryDirectory() as d:
            run("install", "--target", "antigravity", "--dest", d)
            root = Path(d) / "robotics"
            self.assertTrue((root / "plugin.json").exists())
            logo = json.loads((root / "plugin.json").read_text(encoding="utf-8"))["logo"]
            self.assertTrue((root / logo).is_file(), logo)  # Antigravity shows it
            self.assertEqual(md_links(root), [])
            self.assertFalse((root / "rules" / orp.NOTES_NAME).exists())

    def test_unknown_skill_rejected(self):
        self.assertEqual(run("install", "--target", "claude", "--skills", "nope", "--dry-run").returncode, 2)

    def test_frontmatter_portable(self):
        # Limits shared by the strictest SKILL.md loaders.
        for n, v in orp.discover_skills().items():
            self.assertEqual(v["name"], n)
            self.assertRegex(n, r"^[a-z0-9]+(-[a-z0-9]+)*$")
            self.assertLessEqual(len(n), 64)
            self.assertLessEqual(len(v["description"]), 1024, n)

    def test_installed_skills_within_loader_limits(self):
        # Limits read from the loaders' source code (2026-12): Zed rejects a
        # SKILL.md over 100 KB and caps all descriptions at 50 KB; Cline, Roo
        # Code and Zed skip a skill whose name differs from its folder.
        for target, sub in (("claude", "skills"), ("codex", "skills")):
            with tempfile.TemporaryDirectory() as d:
                run("install", "--target", target, "--dest", d)
                total = 0
                for md in (Path(d) / sub).glob("*/SKILL.md"):
                    self.assertLessEqual(md.stat().st_size, 100 * 1024, md)
                    fm = orp.parse_frontmatter(md.read_text(encoding="utf-8"))
                    self.assertEqual(fm["name"], md.parent.name, md)
                    self.assertTrue(1 <= len(fm["description"]) <= 1024, md)
                    total += len(fm["description"].encode("utf-8"))
                self.assertLessEqual(total, 50 * 1024, target)
                # rules folder has no SKILL.md, so loaders skip it instead of failing
                self.assertFalse((Path(d) / sub / orp.RULES_DIR_NAME / "SKILL.md").exists())

    def test_no_machine_paths_in_project_files(self):
        with tempfile.TemporaryDirectory() as d:
            d = os.path.realpath(d)
            for t in ("claude", "codex", "gemini", "agents-md", "cursor", "windsurf", "cline", "copilot"):
                self.assertEqual(run("install", "--target", t, cwd=d).returncode, 0, t)
            for f in ("CLAUDE.md", "AGENTS.md", "GEMINI.md", ".clinerules/orp-safety.md",
                      ".github/copilot-instructions.md", ".cursor/rules/orp-safety.mdc",
                      ".windsurf/rules/orp-safety.md", "orp/rules/" + orp.NOTES_NAME,
                      ".claude/skills/_orp_rules/" + orp.NOTES_NAME,
                      ".agents/skills/iteration/SKILL.md", ".github/skills/_orp_rules/" + orp.NOTES_NAME):
                text = (Path(d) / f).read_text(encoding="utf-8")
                self.assertNotIn(d, text, f)
                self.assertNotIn(str(Path.home()), text, f)
                self.assertNotRegex(text, r"\{(harness|plugin_dir|skills_dir|rules_dir)\}", f)
            self.assertIn("`.claude/skills/_orp_rules/physical_robot_safety.md`", (Path(d) / "CLAUDE.md").read_text(encoding="utf-8"))
            manifests = list(Path(d).rglob(".orp-manifest.*.json"))
            self.assertEqual(len(manifests), 8)
            for m in manifests:
                self.assertNotIn(d, m.read_text(encoding="utf-8"), m.name)
            agents = (Path(d) / "AGENTS.md").read_text(encoding="utf-8")
            self.assertEqual(agents.count(orp.BEGIN), 1)  # codex and agents-md share the file
            self.assertFalse((Path(d) / ".gemini").exists())  # gemini shares .agents with codex
            for sub in (".cursor", ".windsurf", ".cline", ".github", ".agents", ".claude"):
                self.assertTrue((Path(d) / sub / "skills" / "iteration" / "SKILL.md").exists(), sub)
                self.assertEqual(md_links(Path(d) / sub / "skills"), [], sub)
            self.assertEqual(md_links(Path(d) / "orp"), [])
            self.assertTrue((Path(d) / ".cursor/rules/orp-safety.mdc").read_text(encoding="utf-8").startswith("---\ndescription:"))
            for t in ("claude", "codex", "gemini", "agents-md", "cursor", "windsurf", "cline", "copilot"):
                self.assertEqual(run("uninstall", "--target", t, cwd=d).returncode, 0, t)
            self.assertEqual(files(d), [])
            self.assertEqual(list(Path(d).iterdir()), [])

    def test_targets_sharing_a_root_do_not_clobber_each_other(self):
        with tempfile.TemporaryDirectory() as d:
            for t in ("cursor", "windsurf"):
                self.assertEqual(run("install", "--target", t, "--dest", d).returncode, 0)
            self.assertEqual(run("uninstall", "--target", "cursor", "--dest", d).returncode, 0)
            left = files(d)
            self.assertNotIn("rules/orp-safety.mdc", left)
            self.assertIn("rules/orp-safety.md", left)
            self.assertIn("skills/iteration/SKILL.md", left)  # windsurf still needs it
            self.assertEqual(run("uninstall", "--target", "windsurf", "--dest", d).returncode, 0)
            self.assertEqual(files(d), [])

    def test_existing_foreign_files_are_not_overwritten(self):
        with tempfile.TemporaryDirectory() as d:
            mine = Path(d) / "skills" / "iteration" / "SKILL.md"
            mine.parent.mkdir(parents=True)
            mine.write_text("my own skill\n", encoding="utf-8")
            r = run("install", "--target", "claude", "--dest", d)
            self.assertEqual(r.returncode, 3, r.stderr)
            self.assertEqual(files(d), ["skills/iteration/SKILL.md"])
            self.assertEqual(mine.read_text(encoding="utf-8"), "my own skill\n")
            self.assertEqual(run("install", "--target", "claude", "--dest", d, "--force").returncode, 0)
            self.assertNotEqual(mine.read_text(encoding="utf-8"), "my own skill\n")

    def test_reinstall_removes_stale_files_and_is_idempotent(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(run("install", "--target", "claude", "--dest", d).returncode, 0)
            self.assertEqual(run("install", "--target", "claude", "--dest", d).returncode, 0)
            r = run("install", "--target", "claude", "--dest", d, "--skills", "motion-planning")
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertEqual(sorted(p.name for p in (Path(d) / "skills").iterdir()),
                             [orp.RULES_DIR_NAME, "motion-planning"])
            self.assertEqual(run("uninstall", "--target", "claude", "--dest", d).returncode, 0)
            self.assertEqual(files(d), [])

    def test_legacy_manifest_is_migrated(self):
        with tempfile.TemporaryDirectory() as d:
            old = Path(d) / "skills" / "gone" / "SKILL.md"
            old.parent.mkdir(parents=True)
            old.write_text("x", encoding="utf-8")
            (Path(d) / orp.LEGACY_MANIFEST).write_text(json.dumps(
                {"target": "claude", "files": [str(old)], "blocks": []}), encoding="utf-8")
            self.assertEqual(run("install", "--target", "claude", "--dest", d).returncode, 0)
            self.assertFalse(old.exists())
            self.assertFalse((Path(d) / orp.LEGACY_MANIFEST).exists())
            self.assertTrue((Path(d) / ".orp-manifest.claude.json").exists())

    def installed(self, d):
        return {p.name for p in (Path(d) / "skills").iterdir()} - {orp.RULES_DIR_NAME}

    def test_skill_subset_pulls_only_required_skills(self):
        with tempfile.TemporaryDirectory() as d:
            r = run("install", "--target", "claude", "--dest", d, "--skills", "pick-and-place")
            self.assertEqual(r.returncode, 0, r.stderr)
            # uses workspace-calibration's script; only links the other three
            self.assertEqual(self.installed(d), {"pick-and-place", "workspace-calibration"})
            self.assertIn("Related skills not installed", r.stdout)
            self.assertIn("motion-planning", r.stdout)
            # no link points at a file that was not installed, rules included
            self.assertEqual(md_links(Path(d) / "skills"), [])
            txt = (Path(d) / "skills" / "pick-and-place" / "SKILL.md").read_text(encoding="utf-8")
            self.assertIn("(skill `motion-planning` is not installed)", txt)
            self.assertIn("](../workspace-calibration/SKILL.md)", txt)
        with tempfile.TemporaryDirectory() as d:
            run("install", "--target", "claude", "--dest", d, "--skills", "mujoco-audit")
            self.assertEqual(self.installed(d), {"mujoco-audit", "mujoco-showcase-shot"})
        with tempfile.TemporaryDirectory() as d:  # dependency found in Python, not Markdown
            run("install", "--target", "claude", "--dest", d, "--skills", "fr3-duo-control")
            self.assertLessEqual({"motion-planning", "rgb-object-localization", "visual-servoing"},
                                 self.installed(d))

    def test_skill_subset_flags(self):
        with tempfile.TemporaryDirectory() as d:
            run("install", "--target", "claude", "--dest", d, "--skills", "pick-and-place", "--with-related")
            self.assertEqual(self.installed(d), {"pick-and-place", "workspace-calibration",
                                                 "motion-planning", "rgb-object-localization", "visual-servoing"})
            self.assertEqual(md_links(Path(d) / "skills"), [])
        with tempfile.TemporaryDirectory() as d:
            run("install", "--target", "claude", "--dest", d, "--skills", "pick-and-place", "--no-deps")
            self.assertEqual(self.installed(d), {"pick-and-place"})
            self.assertEqual(md_links(Path(d) / "skills"), [])
        with tempfile.TemporaryDirectory() as d:  # flat layout gets the same treatment
            run("install", "--target", "agents-md", "--dest", d, "--skills", "mujoco-audit")
            self.assertEqual(md_links(Path(d) / "orp"), [])

    def test_short_descriptions(self):
        short = orp.short_descriptions()
        self.assertEqual(set(short), set(orp.discover_skills()))
        for n, v in short.items():
            self.assertLessEqual(len(v), 200, n)
        with tempfile.TemporaryDirectory() as d:
            run("install", "--target", "codex", "--dest", d)  # default: short
            for n, v in short.items():
                fm = orp.parse_frontmatter((Path(d) / "skills" / n / "SKILL.md").read_text(encoding="utf-8"))
                self.assertEqual((fm["name"], fm["description"]), (n, v))
                self.assertIn("metadata:", (Path(d) / "skills" / n / "SKILL.md").read_text(encoding="utf-8").split("\n---\n")[0])
        with tempfile.TemporaryDirectory() as d:
            run("install", "--target", "claude", "--dest", d)  # default: full
            for n, s in orp.discover_skills().items():
                fm = orp.parse_frontmatter((Path(d) / "skills" / n / "SKILL.md").read_text(encoding="utf-8"))
                self.assertEqual(fm["description"], s["description"])
        with tempfile.TemporaryDirectory() as d:
            run("install", "--target", "claude", "--dest", d, "--descriptions", "short")
            fm = orp.parse_frontmatter((Path(d) / "skills" / "mujoco-audit" / "SKILL.md").read_text(encoding="utf-8"))
            self.assertEqual(fm["description"], short["mujoco-audit"])

    def test_codex_and_gemini_share_one_copy(self):
        with tempfile.TemporaryDirectory() as d:
            d = os.path.realpath(d)
            for t in ("codex", "gemini"):
                self.assertEqual(run("install", "--target", t, cwd=d).returncode, 0, t)
            self.assertTrue((Path(d) / ".agents/skills/iteration/SKILL.md").exists())
            self.assertIn(orp.BEGIN, (Path(d) / "GEMINI.md").read_text(encoding="utf-8"))
            self.assertIn(orp.BEGIN, (Path(d) / "AGENTS.md").read_text(encoding="utf-8"))
            run("uninstall", "--target", "gemini", cwd=d)
            self.assertTrue((Path(d) / ".agents/skills/iteration/SKILL.md").exists())  # codex still needs it
            self.assertFalse((Path(d) / "GEMINI.md").exists())
            run("uninstall", "--target", "codex", cwd=d)
            self.assertEqual(files(d), [])

    def test_old_gemini_install_is_moved(self):
        with tempfile.TemporaryDirectory() as d:
            d = os.path.realpath(d)
            old = Path(d) / ".gemini" / "skills" / "iteration" / "SKILL.md"
            old.parent.mkdir(parents=True)
            old.write_text("old copy", encoding="utf-8")
            (Path(d) / ".gemini" / ".orp-manifest.gemini.json").write_text(json.dumps(
                {"version": 2, "target": "gemini", "files": ["skills/iteration/SKILL.md"], "blocks": ["../GEMINI.md"]}), encoding="utf-8")
            r = run("install", "--target", "gemini", cwd=d)
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertIn("Moved the earlier install", r.stdout)
            self.assertFalse((Path(d) / ".gemini").exists())
            self.assertTrue((Path(d) / ".agents/skills/iteration/SKILL.md").exists())

    def test_full_install_keeps_every_link(self):
        with tempfile.TemporaryDirectory() as d:
            run("install", "--target", "claude", "--dest", d)
            for f in (Path(d) / "skills").rglob("*.md"):
                self.assertNotIn("is not installed)", f.read_text(encoding="utf-8"), f.name)

    def test_status_reports_installs_and_missing_files(self):
        with tempfile.TemporaryDirectory() as d:
            d = os.path.realpath(d)
            r = run("status", cwd=d)
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertEqual(files(d), [])  # read-only
            run("install", "--target", "cursor", "--skills", "motion-planning", cwd=d)
            r = run("status", "--target", "cursor", "-v", cwd=d)
            self.assertIn("cursor [project]", r.stdout)
            self.assertIn("1 skills", r.stdout)
            self.assertIn("motion-planning", r.stdout)
            self.assertNotIn("WARNING", r.stdout)
            (Path(d) / ".cursor/skills/motion-planning/SKILL.md").unlink()
            self.assertIn("1 installed file(s) are missing", run("status", "--target", "cursor", cwd=d).stdout)

    def test_unsupported_scope_rejected(self):
        self.assertEqual(run("install", "--target", "chatgpt", "--scope", "user", "--dry-run").returncode, 2)
        self.assertEqual(run("install", "--target", "antigravity", "--scope", "project", "--dry-run").returncode, 2)

    def test_file_in_the_way_is_reported(self):
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / ".clinerules").write_text("old single-file rules\n", encoding="utf-8")
            r = run("install", "--target", "cline", cwd=d)
            self.assertEqual(r.returncode, 3, r.stderr)
            self.assertEqual(files(d), [".clinerules"])

    def test_every_hardware_skill_can_reach_the_safety_rule(self):
        self.assertLessEqual(orp.HARDWARE_SKILLS, set(orp.discover_skills()))
        with tempfile.TemporaryDirectory() as d:
            run("install", "--target", "cursor", "--dest", d)
            for n in orp.discover_skills():
                head = (Path(d) / "skills" / n / "SKILL.md").read_text(encoding="utf-8").split("\n# ", 1)[0]
                self.assertTrue(head.startswith("---\nname: " + n + "\n"), n)
                self.assertIn(orp.NOTES_NAME, head, n)
                self.assertEqual(orp.SAFETY_RULE in head, n in orp.HARDWARE_SKILLS, n)
        with tempfile.TemporaryDirectory() as d:
            run("install", "--target", "antigravity", "--dest", d)  # upstream files untouched
            for n, s in orp.discover_skills().items():
                if n in orp.official_mujoco_skills():
                    continue  # not installed for Antigravity by default
                self.assertEqual((Path(d) / "robotics" / "skills" / n / "SKILL.md").read_bytes(),
                                 (s["dir"] / "SKILL.md").read_bytes(), n)

    def test_official_mujoco_skills(self):
        official = orp.official_mujoco_skills()
        self.assertEqual(len(official), 8)
        r = subprocess.run([sys.executable, "-I", str(REPO / "tools/sync_mujoco_skills.py"), "--check"],
                           capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)  # copies untouched since the last sync
        for n in official:
            self.assertEqual(orp.parse_frontmatter((REPO / "skills" / n / "SKILL.md").read_text(encoding="utf-8"))["name"], n)
            text = "".join(f.read_text(encoding="utf-8") for f in (REPO / "skills" / n).rglob("*.md"))
            self.assertNotRegex(text, r"\]\((?:\.\./){2,}[^)]*\.rst", n)  # repo links became URLs
        with tempfile.TemporaryDirectory() as d:
            run("install", "--target", "claude", "--dest", d)
            self.assertEqual(md_links(Path(d) / "skills"), [])
        with tempfile.TemporaryDirectory() as d:  # Antigravity's marketplace already has them
            r = run("install", "--target", "antigravity", "--dest", d)
            got = {p.name for p in (Path(d) / "robotics" / "skills").iterdir()}
            self.assertFalse(got & official)
            self.assertIn("Skipping the official MuJoCo skills", r.stdout)
            run("install", "--target", "antigravity", "--dest", d, "--skills", "mujoco-python")
            self.assertTrue((Path(d) / "robotics/skills/mujoco-python/SKILL.md").exists())

    def test_update_keeps_options_and_repairs(self):
        with tempfile.TemporaryDirectory() as d:
            run("install", "--target", "claude", "--dest", d, "--skills", "pick-and-place",
                "--descriptions", "short")
            mf = json.loads((Path(d) / ".orp-manifest.claude.json").read_text(encoding="utf-8"))
            self.assertEqual(mf["options"]["skills"], ["pick-and-place"])  # as asked, not expanded
            lost = Path(d) / "skills" / "pick-and-place" / "SKILL.md"
            lost.unlink()
            self.assertIn("1 installed file(s) are missing", run("status", "--dest", d).stdout)
            before = files(d)
            r = run("update", "--dest", d, "--dry-run")
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertEqual(files(d), before)  # dry run writes nothing
            r = run("update", "--dest", d)
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertTrue(lost.exists())
            self.assertEqual(self.installed(d), {"pick-and-place", "workspace-calibration"})
            fm = orp.parse_frontmatter(lost.read_text(encoding="utf-8"))
            self.assertEqual(fm["description"], orp.short_descriptions()["pick-and-place"])

    def test_update_of_old_full_install_adds_new_skills(self):
        with tempfile.TemporaryDirectory() as d:
            run("install", "--target", "claude", "--dest", d)
            mfp = Path(d) / ".orp-manifest.claude.json"
            mf = json.loads(mfp.read_text(encoding="utf-8"))
            mf.pop("options")  # as written by earlier versions
            mf["files"] = [f for f in mf["files"] if not f.startswith("skills/mujoco-python/")]
            mfp.write_text(json.dumps(mf), encoding="utf-8")
            shutil.rmtree(Path(d) / "skills" / "mujoco-python")
            self.assertEqual(run("update", "--dest", d).returncode, 0)
            self.assertIn("mujoco-python", self.installed(d))  # inferred: it was a full install
        with tempfile.TemporaryDirectory() as d:  # an old subset stays a subset
            run("install", "--target", "claude", "--dest", d, "--skills", "motion-planning")
            mfp = Path(d) / ".orp-manifest.claude.json"
            mf = json.loads(mfp.read_text(encoding="utf-8"))
            mf.pop("options")
            mfp.write_text(json.dumps(mf), encoding="utf-8")
            run("update", "--dest", d)
            self.assertEqual(self.installed(d), {"motion-planning"})

    def test_upstream_copies_untouched(self):
        # Python caches written by running or compiling a skill's scripts are not edits.
        cache = REPO / "skills" / "mujoco-python" / "__pycache__" / "orp_test.pyc"
        cache.parent.mkdir(exist_ok=True)
        cache.write_bytes(b"x")
        try:
            self._check_upstream()
        finally:
            cache.unlink()
            try:
                cache.parent.rmdir()
            except OSError:
                pass

    def _check_upstream(self):
        for script in ("sync_robotics_plugin.py", "sync_mujoco_skills.py"):
            r = subprocess.run([sys.executable, "-I", str(REPO / "tools" / script), "--check"],
                               capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, (script, r.stderr))

    def test_sidecar_pulls_mujoco_studio(self):
        with tempfile.TemporaryDirectory() as d:
            run("install", "--target", "claude", "--dest", d, "--skills", "mujoco-studio-sidecar")
            self.assertEqual(self.installed(d), {"mujoco-studio-sidecar", "mujoco-studio"})


if __name__ == "__main__":
    unittest.main()
