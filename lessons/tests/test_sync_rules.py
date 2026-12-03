"""Tests for scripts/sync_rules.py on temporary folders. No real agent folder is touched."""
import contextlib, io, json, os, shutil, subprocess, sys, tempfile, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "scripts"))
import sync_rules as s  # noqa: E402


def write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)


def read(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


class SyncTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.repo = os.path.join(self.tmp, "repo")
        write(os.path.join(self.repo, "rules", "README.md"), "# Rules\n")
        write(os.path.join(self.repo, "rules", "testing.md"), "# Testing\n\n- Test it.\n")
        write(os.path.join(self.repo, "rules", "security.md"), "# Security basics\n\n- No secrets.\n")
        write(os.path.join(self.repo, "private", "rules", "personal.md"), "# Personal\n\n- Answer briefly.\n")
        self.claude = os.path.join(self.tmp, "home", ".claude", "rules")
        self.gemini = os.path.join(self.tmp, "home", ".gemini", "config", "rules")
        os.makedirs(os.path.dirname(self.claude))
        os.makedirs(os.path.dirname(self.gemini))

    def tearDown(self):
        for t in (self.claude, self.gemini):
            if s.is_link(t):
                s.detach(t)
        shutil.rmtree(self.tmp, ignore_errors=True)

    def run_sync(self, *extra):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            s.main(["--repo", self.repo, "--target", f"claude={self.claude}",
                    "--target", f"gemini={self.gemini}", *extra])
        return out.getvalue()

    def test_assembles_all_library_and_private_rules(self):
        self.run_sync()
        for t in (self.claude, self.gemini):
            self.assertEqual(sorted(f for f in os.listdir(t) if f.endswith(".md")),
                             ["personal.md", "security.md", "testing.md"])
        self.assertEqual(read(os.path.join(self.claude, "testing.md")), "# Testing\n\n- Test it.\n")

    def test_gemini_files_get_trigger_and_description(self):
        self.run_sync()
        text = read(os.path.join(self.gemini, "security.md"))
        self.assertTrue(text.startswith('---\ntrigger: always_on\ndescription: "Security basics"\n---\n# Security'))

    def test_claude_drops_antigravity_keys_and_keeps_others(self):
        write(os.path.join(self.repo, "private", "rules", "web.md"),
              "---\ntrigger: glob\nglobs: *.tsx\npaths: src/**\n---\n# Web\n")
        write(os.path.join(self.repo, "private", "rules", "learned.md"),
              "---\ntrigger: always_on\ndescription: x\n---\n# Learned\n")
        self.run_sync()
        self.assertEqual(read(os.path.join(self.claude, "web.md")), "---\npaths: src/**\n---\n# Web\n")
        self.assertEqual(read(os.path.join(self.claude, "learned.md")), "# Learned\n")
        self.assertTrue(read(os.path.join(self.gemini, "web.md")).startswith("---\ntrigger: glob\n"))

    def test_name_collision_stops_before_any_change(self):
        write(os.path.join(self.repo, "private", "rules", "testing.md"), "# Mine\n")
        with self.assertRaises(SystemExit):
            self.run_sync()
        self.assertFalse(os.path.exists(self.claude))
        self.assertFalse(os.path.exists(self.gemini))

    def test_dry_run_changes_nothing(self):
        out = self.run_sync("--dry-run")
        self.assertIn("would write", out)
        self.assertFalse(os.path.exists(self.claude))

    def test_a_rule_removed_from_the_library_is_removed_only_from_managed_files(self):
        self.run_sync()
        os.remove(os.path.join(self.repo, "rules", "security.md"))
        write(os.path.join(self.claude, "notes.txt"), "keep me")
        self.run_sync()
        self.assertFalse(os.path.exists(os.path.join(self.claude, "security.md")))
        self.assertEqual(read(os.path.join(self.claude, "notes.txt")), "keep me")
        self.assertEqual(json.loads(read(os.path.join(self.claude, s.MANIFEST)))["files"],
                         ["personal.md", "testing.md"])

    def test_foreign_rule_is_adopted_into_private_not_deleted(self):
        self.run_sync()
        write(os.path.join(self.gemini, "learned.md"), "---\ntrigger: always_on\n---\n# Learned\n")
        write(os.path.join(self.gemini, "personal.md.bak"), "x")
        self.run_sync()
        adopted = os.path.join(self.repo, "private", "rules", "learned.md")
        self.assertTrue(os.path.isfile(adopted))
        self.run_sync()
        self.assertEqual(read(os.path.join(self.claude, "learned.md")), "# Learned\n")
        self.assertTrue(os.path.isfile(os.path.join(self.gemini, "personal.md.bak")))

    def test_adoption_never_overwrites_a_private_rule(self):
        self.run_sync()
        os.remove(os.path.join(self.claude, s.MANIFEST))  # personal.md now looks foreign
        write(os.path.join(self.claude, "personal.md"), "# Edited in the agent folder\n")
        self.run_sync()
        self.assertEqual(read(os.path.join(self.repo, "private", "rules", "personal.md")),
                         "# Personal\n\n- Answer briefly.\n")
        self.assertEqual(read(os.path.join(self.repo, "private", "rules", "personal.from-claude.md")),
                         "# Edited in the agent folder\n")

    def test_hand_copied_library_rule_is_taken_over_not_adopted(self):
        write(os.path.join(self.claude, "testing.md"), read(os.path.join(self.repo, "rules", "testing.md")))
        self.run_sync()
        self.run_sync()
        self.assertFalse(os.path.exists(os.path.join(self.repo, "private", "rules", "testing.md")))
        self.assertIn("testing.md", json.loads(read(os.path.join(self.claude, s.MANIFEST)))["files"])

    def test_changed_file_with_a_library_name_is_adopted_under_another_name(self):
        write(os.path.join(self.gemini, "testing.md"), "# My own testing rule\n")
        self.run_sync()
        self.run_sync()  # must not stop on a name collision
        self.assertFalse(os.path.exists(os.path.join(self.repo, "private", "rules", "testing.md")))
        self.assertEqual(read(os.path.join(self.repo, "private", "rules", "testing.from-gemini.md")),
                         "# My own testing rule\n")
        self.assertIn("- Test it.", read(os.path.join(self.gemini, "testing.md")))
        self.assertTrue(os.path.isfile(os.path.join(self.gemini, "testing.from-gemini.md")))

    def make_link(self, link, target):
        if os.name == "nt":
            subprocess.run(["cmd", "/c", "mklink", "/J", link, target], check=True, capture_output=True)
        else:
            os.symlink(target, link)

    def test_link_target_is_detached_and_its_contents_kept(self):
        pointed = os.path.join(self.tmp, "elsewhere")
        write(os.path.join(pointed, "keep.md"), "# Keep\n")
        self.make_link(self.gemini, pointed)
        self.assertTrue(s.is_link(self.gemini))
        self.run_sync()
        self.assertEqual(read(os.path.join(pointed, "keep.md")), "# Keep\n")
        self.assertFalse(s.is_link(self.gemini))
        self.assertFalse(os.path.exists(os.path.join(self.gemini, "keep.md")))
        self.assertTrue(os.path.isfile(os.path.join(self.gemini, "testing.md")))
        self.assertFalse(os.path.exists(os.path.join(self.repo, "private", "rules", "keep.md")))

    def test_link_into_private_rules_does_not_adopt_into_itself(self):
        self.make_link(self.claude, os.path.join(self.repo, "private", "rules"))
        self.run_sync()
        self.assertEqual(sorted(os.listdir(os.path.join(self.repo, "private", "rules"))), ["personal.md"])
        self.assertTrue(os.path.isfile(os.path.join(self.claude, "personal.md")))

    def test_missing_agent_is_skipped(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            s.main(["--repo", self.repo, "--target", f"claude={os.path.join(self.tmp, 'nope', 'rules')}"])
        self.assertIn("agent not installed", out.getvalue())


if __name__ == "__main__":
    unittest.main()
