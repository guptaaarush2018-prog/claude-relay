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


# Plays one entry of FAKE_PLAN per call: write the given handoff to RELAY_NEXT (as the
# handoff tool does), print, then exit with the given code. Each call's argv and
# RELAY_NEXT are appended to FAKE_CALLS. "branches" are appended to RELAY_BRANCHES the same way.
PLAN_CLAUDE = """#!/usr/bin/env python3
import json, os, sys
calls = os.environ["FAKE_CALLS"]
n = sum(1 for _ in open(calls)) if os.path.exists(calls) else 0
plan = json.load(open(os.environ["FAKE_PLAN"]))
step = plan[n] if n < len(plan) else {}
with open(calls, "a") as f:
    f.write(json.dumps({"argv": sys.argv[1:], "next": os.environ.get("RELAY_NEXT"),
                        "branches": os.environ.get("RELAY_BRANCHES"), "cwd": os.getcwd(),
                        "stdin": sys.stdin.read()}) + "\\n")
for b in step.get("branches", []):
    notes = os.path.join(os.environ["FAKE_DIR"], b["slug"] + ".md")
    open(notes, "w").write("# " + b["slug"] + "\\n")
    with open(os.environ["RELAY_BRANCHES"], "a") as q:
        q.write("\\t".join([b.get("model", "sonnet"), b.get("dir", os.getcwd()), notes, b["slug"].upper()]) + "\\n")
h = step.get("handoff")
if h:
    notes = os.path.join(os.environ["FAKE_DIR"], h["slug"] + ".md")
    open(notes, "w").write("# " + h["title"] + "\\n")
    target = h.get("to") or os.environ["RELAY_NEXT"]
    open(target, "w").write(h["model"] + "\\n" + notes + "\\n" + h["title"] + "\\n")
print("session", n + 1, "ok")
sys.exit(step.get("exit", 0))
"""


class ContinueTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        bindir = self.tmp / "bin"
        bindir.mkdir()
        fake = bindir / "claude"
        fake.write_text(PLAN_CLAUDE)
        fake.chmod(0o755)
        self.work = self.tmp / "work"
        self.work.mkdir()
        self.notes = self.tmp / "task.md"
        self.notes.write_text("# task\nTools: Agent\n")
        self.calls = self.tmp / "calls.jsonl"
        self.env = {
            "PATH": f"{bindir}:/usr/bin:/bin",
            "HOME": str(self.tmp),
            "TMPDIR": str(self.tmp),
            "FAKE_CALLS": str(self.calls),
            "FAKE_PLAN": str(self.tmp / "plan.json"),
            "FAKE_DIR": str(self.tmp),
        }

    def run_plan(self, plan, **env):
        (self.tmp / "plan.json").write_text(json.dumps(plan))
        cmd = [str(SCRIPT), str(self.work), "opus", str(self.notes), "T"]
        r = subprocess.run(cmd, env=dict(self.env, **env), capture_output=True, text=True, input="TASK TEXT")
        calls = [json.loads(l) for l in self.calls.read_text().splitlines()] if self.calls.exists() else []
        return r, calls

    @staticmethod
    def handoff(slug, model="sonnet", **kw):
        return {"handoff": {"slug": slug, "model": model, "title": slug.upper(), **kw}}

    def test_no_handoff_runs_once(self):
        r, calls = self.run_plan([{}])
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(len(calls), 1)
        self.assertTrue(calls[0]["next"])
        self.assertNotIn("continuing", r.stdout)
        self.assertTrue(r.stdout.rstrip().endswith("session 1 ok"))
        self.assertFalse(Path(calls[0]["next"]).exists(), "pointer file is removed")

    def test_one_handoff_then_finish(self):
        r, calls = self.run_plan([self.handoff("part-2"), {}], RELAY_LEAN="1")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(len(calls), 2)
        second = calls[1]["argv"]
        nxt = self.tmp / "part-2.md"
        self.assertTrue(second[1].startswith(f"[relay:sonnet] PART-2. Read {nxt} "))
        self.assertEqual(second[2:], ["--model", "opus", "--permission-mode", "auto",
                                      "--strict-mcp-config", "--tools", "Bash,Read,Edit,Write,Skill,Agent"])
        self.assertEqual(calls[0]["argv"][2:], second[2:], "same lean settings as the first session")
        self.assertEqual([c["stdin"] for c in calls], ["", ""], "no session reads the task text on stdin")
        self.assertIn("session 1 ok", (self.tmp / "task.log").read_text())
        self.assertIn("session 2 ok", (self.tmp / "part-2.log").read_text())
        self.assertIn(f"continuing (1 of 4) on sonnet: {nxt}", r.stdout)
        self.assertTrue(r.stdout.rstrip().endswith("session 2 ok"), "the tail is the last session's")

    def test_cap_stops_with_the_pending_notes(self):
        plan = [self.handoff("a"), self.handoff("b"), self.handoff("c")]
        r, calls = self.run_plan(plan, RELAY_MAX_CONTINUES="2")
        self.assertEqual(r.returncode, 3)
        self.assertEqual(len(calls), 3)
        self.assertIn(f"cap (2) reached; handoff notes not run: {self.tmp / 'c.md'}", r.stdout)
        self.assertIn("not run", r.stderr)

    def test_failed_session_stops_the_chain(self):
        r, calls = self.run_plan([self.handoff("a"), {**self.handoff("b"), "exit": 5}, {}])
        self.assertEqual(r.returncode, 5)
        self.assertEqual(len(calls), 2)
        self.assertIn(f"stopped after exit 5; handoff notes not run: {self.tmp / 'b.md'}", r.stdout)

    @staticmethod
    def branch(slug, **kw):
        return {"slug": slug, **kw}

    def prompts(self, calls):
        return [c["argv"][1].split(". Read ")[0] for c in calls]

    def test_one_branch_then_finish(self):
        other = self.tmp / "other"
        other.mkdir()
        r, calls = self.run_plan([{"branches": [self.branch("b1", model="opus", dir=str(other))]}, {}],
                                 RELAY_LEAN="1")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(self.prompts(calls), ["[relay:opus] T", "[relay:opus] B1"])
        self.assertEqual(calls[1]["cwd"], str(other.resolve()))
        self.assertEqual(calls[0]["argv"][2:], calls[1]["argv"][2:], "same lean settings as the first session")
        self.assertEqual(calls[1]["stdin"], "")
        self.assertIn(f"branch (1 of 4) on opus in {other}: {self.tmp / 'b1.md'}", r.stdout)
        self.assertIn("session 2 ok", (self.tmp / "b1.log").read_text())
        self.assertTrue(r.stdout.rstrip().endswith("session 2 ok"))
        self.assertFalse(Path(calls[0]["branches"]).exists(), "queue file is removed")

    def test_branch_waits_for_the_main_chain(self):
        plan = [{**self.handoff("part-2"), "branches": [self.branch("b1")]}, {}, {}]
        r, calls = self.run_plan(plan)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(self.prompts(calls), ["[relay:opus] T", "[relay:sonnet] PART-2", "[relay:sonnet] B1"])
        self.assertEqual(calls[2]["cwd"], str(self.work.resolve()), "branch defaults to the project folder")
        self.assertIn("continuing (1 of 4)", r.stdout)
        self.assertIn("branch (2 of 4)", r.stdout)

    def test_branch_that_branches_and_continues(self):
        plan = [{"branches": [self.branch("b1"), self.branch("b2")]},
                {**self.handoff("b1-part-2"), "branches": [self.branch("b3")]}, {}, {}, {}]
        r, calls = self.run_plan(plan)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(self.prompts(calls), ["[relay:opus] T", "[relay:sonnet] B1", "[relay:sonnet] B1-PART-2",
                                               "[relay:sonnet] B2", "[relay:sonnet] B3"])

    def test_cap_counts_continues_and_branches(self):
        plan = [{**self.handoff("c1"), "branches": [self.branch("b1")]},
                {**self.handoff("c2"), "branches": [self.branch("b2")]}, {}, {}]
        r, calls = self.run_plan(plan, RELAY_MAX_SESSIONS="2")
        self.assertEqual(r.returncode, 3)
        self.assertEqual(self.prompts(calls), ["[relay:opus] T", "[relay:sonnet] C1", "[relay:sonnet] C2"],
                         "the main chain runs first")
        for f in ("b1", "b2"):
            self.assertIn(f"cap (2) reached; handoff notes not run: {self.tmp / (f + '.md')}", r.stdout)

    def test_max_continues_still_caps(self):
        r, calls = self.run_plan([{"branches": [self.branch("b1"), self.branch("b2")]}, {}, {}],
                                 RELAY_MAX_CONTINUES="1")
        self.assertEqual(r.returncode, 3)
        self.assertEqual(len(calls), 2)
        self.assertIn(f"handoff notes not run: {self.tmp / 'b2.md'}", r.stdout)

    def test_failing_branch_then_a_good_one(self):
        plan = [{"branches": [self.branch("bad"), self.branch("good")]},
                {**self.handoff("bad-2"), "branches": [self.branch("bad-child")], "exit": 6}, {}]
        r, calls = self.run_plan(plan)
        self.assertEqual(r.returncode, 6)
        self.assertEqual(self.prompts(calls), ["[relay:opus] T", "[relay:sonnet] BAD", "[relay:sonnet] GOOD"])
        self.assertIn(f"failed: {self.tmp / 'bad.md'}", r.stdout)
        self.assertIn(f"not run, its session failed: {self.tmp / 'bad-child.md'}", r.stdout)
        self.assertIn(f"stopped after exit 6; handoff notes not run: {self.tmp / 'bad-2.md'}", r.stdout)
        self.assertTrue(r.stdout.rstrip().endswith("session 3 ok"))

    def test_failed_main_session_still_runs_earlier_branches(self):
        plan = [{**self.handoff("part-2"), "branches": [self.branch("b1")]},
                {"branches": [self.branch("b2")], "exit": 5}, {}]
        r, calls = self.run_plan(plan)
        self.assertEqual(r.returncode, 5)
        self.assertEqual(self.prompts(calls), ["[relay:opus] T", "[relay:sonnet] PART-2", "[relay:sonnet] B1"])
        self.assertIn(f"not run, its session failed: {self.tmp / 'b2.md'}", r.stdout)

    def test_old_plugin_continue_is_still_picked_up(self):
        # A 0.5 plugin knows only RELAY_NEXT and writes the same three lines.
        r, calls = self.run_plan([self.handoff("part-2"), {}])
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(len(calls), 2)
        self.assertNotIn("branch", r.stdout)

    def test_handoff_from_another_run_is_ignored(self):
        other = self.tmp / "other-run-next"
        other.write_text("")
        r, calls = self.run_plan([self.handoff("theirs", to=str(other))])
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(len(calls), 1)
        self.assertIn("theirs.md", other.read_text())


if __name__ == "__main__":
    unittest.main()
