"""Tests for relay-run. Run: python3 -m unittest discover relay/tests

A fake `claude` on PATH writes its arguments to a file, so nothing is spent.
"""
import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent.parent / "bin" / "relay-run"

FAKE_CLAUDE = """#!/usr/bin/env python3
import json, os, sys
json.dump(sys.argv[1:], open(os.environ["FAKE_ARGS"], "w"))
print("worker ok")
"""


class RelayRunTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        bindir = self.tmp / "bin"
        bindir.mkdir()
        fake = bindir / "claude"
        fake.write_text(FAKE_CLAUDE)
        fake.chmod(0o755)
        self.work = self.tmp / "work"
        self.work.mkdir()
        self.home = self.tmp / "home"
        self.home.mkdir()
        self.notes = self.tmp / "task.md"
        self.notes.write_text("# task\nDo the thing.\n")
        self.args_file = self.tmp / "args.json"
        self.env = {
            "PATH": f"{bindir}:/usr/bin:/bin",
            "HOME": str(self.home),
            "TMPDIR": str(self.tmp),
            "FAKE_ARGS": str(self.args_file),
        }

    def run_script(self, *pre, env=None):
        e = dict(self.env, **(env or {}))
        cmd = [str(SCRIPT), *pre, str(self.work), "sonnet", str(self.notes), "T"]
        return subprocess.run(cmd, env=e, capture_output=True, text=True)

    def argv(self, **env):
        r = self.run_script(env=env)
        self.assertEqual(r.returncode, 0, r.stderr)
        return json.loads(self.args_file.read_text())

    def prompt(self):
        return (f"[relay:sonnet] T. Read {self.notes} and carry out its next steps. Open only the files "
                "it names unless you need more. Nobody is at the keyboard: do not ask questions; decide "
                "and note the decision. Never push, publish, send, delete work or spend money. End with a "
                "short report: what you did, what you verified, what is left.")

    def test_default_command_unchanged(self):
        self.assertEqual(self.argv(), ["-p", self.prompt(), "--model", "opus", "--permission-mode", "auto"])
        # Anything other than exactly 1 leaves it unchanged too.
        self.assertEqual(self.argv(RELAY_LEAN="0"), ["-p", self.prompt(), "--model", "opus", "--permission-mode", "auto"])
        self.assertTrue((self.tmp / "task.log").read_text().startswith("worker ok"))

    def test_lean_command(self):
        a = self.argv(RELAY_LEAN="1")
        self.assertEqual(a[:6], ["-p", self.prompt(), "--model", "opus", "--permission-mode", "auto"])
        self.assertEqual(a[6:], ["--strict-mcp-config", "--tools", "Bash,Read,Edit,Write,Skill"])

    def test_lean_tools_line(self):
        self.notes.write_text("# task\nTools: WebSearch, Agent\n")
        self.assertEqual(self.argv(RELAY_LEAN="1")[6:],
                         ["--strict-mcp-config", "--tools", "Bash,Read,Edit,Write,Skill,WebSearch,Agent"])

    def test_lean_mcp_line_from_project_scope(self):
        server = {"type": "stdio", "command": "/bin/echo", "args": [], "env": {}}
        (self.home / ".claude.json").write_text(json.dumps(
            {"mcpServers": {"other": server}, "projects": {str(self.tmp): {"mcpServers": {"Studio": server}}}}))
        self.notes.write_text("# task\nMCP: Studio\n")
        # Capture the config while it exists: the fake copies it next to the args.
        fake = self.tmp / "bin" / "claude"
        fake.write_text(FAKE_CLAUDE + "import shutil; i = sys.argv.index('--mcp-config'); "
                        "shutil.copy(sys.argv[i + 1], os.environ['FAKE_ARGS'] + '.mcp')\n")
        a = self.argv(RELAY_LEAN="1")
        self.assertEqual(a[6:9], ["--strict-mcp-config", "--tools", "Bash,Read,Edit,Write,Skill"])
        self.assertEqual(a[9], "--mcp-config")
        self.assertFalse(Path(a[10]).exists(), "config file is removed after the run")
        self.assertEqual(json.loads(Path(str(self.args_file) + ".mcp").read_text()), {"mcpServers": {"Studio": server}})

    def test_lean_mcp_missing_falls_back_to_full_start(self):
        self.notes.write_text("# task\nMCP: Nowhere\n")
        r = self.run_script(env={"RELAY_LEAN": "1"})
        self.assertEqual(r.returncode, 0)
        self.assertIn("not found: Nowhere", r.stderr)
        self.assertEqual(json.loads(self.args_file.read_text()),
                         ["-p", self.prompt(), "--model", "opus", "--permission-mode", "auto"])

    def test_lean_reads_relative_notes_path(self):
        self.notes.write_text("Tools: Agent\n")
        e = dict(self.env, RELAY_LEAN="1")
        r = subprocess.run([str(SCRIPT), str(self.work), "sonnet", "task.md", "T"], env=e, cwd=self.tmp,
                           capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertNotIn("No such file", r.stderr)
        self.assertEqual(json.loads(self.args_file.read_text())[6:],
                         ["--strict-mcp-config", "--tools", "Bash,Read,Edit,Write,Skill,Agent"])

    def test_lean_mcp_none(self):
        self.notes.write_text("MCP: none\n")
        self.assertEqual(self.argv(RELAY_LEAN="1")[6:], ["--strict-mcp-config", "--tools", "Bash,Read,Edit,Write,Skill"])

    def test_dry_run_prints_and_runs_nothing(self):
        r = self.run_script("--dry-run")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertFalse(self.args_file.exists())
        self.assertTrue(r.stdout.startswith("claude -p "))
        self.assertIn("--permission-mode auto > ", r.stdout)
        r = self.run_script("--dry-run", env={"RELAY_LEAN": "1"})
        self.assertIn("--strict-mcp-config --tools Bash\\,Read\\,Edit\\,Write\\,Skill", r.stdout)
        self.assertFalse(self.args_file.exists())


if __name__ == "__main__":
    unittest.main()
