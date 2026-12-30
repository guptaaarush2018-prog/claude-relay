"""Tests for relay-orchestrate. Run: python3 -m unittest discover relay/tests

A fake `claude` on PATH stands in for both the planner and the workers, so nothing is spent.
"""
import io
import json
import os
import subprocess
import tempfile
import time
import unittest
from contextlib import redirect_stdout, redirect_stderr
from datetime import datetime, timezone
from importlib.machinery import SourceFileLoader
from importlib.util import module_from_spec, spec_from_loader
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent.parent / "bin" / "relay-orchestrate"
loader = SourceFileLoader("relay_orchestrate", str(SCRIPT))
orch = module_from_spec(spec_from_loader("relay_orchestrate", loader))
loader.exec_module(orch)

# The planner gets cwd = orchestrator folder (it has RULES.md): write the task list from $FAKE_NEXT.
# Anywhere else it acts as a worker and prints $FAKE_WORKER_OUT, exiting $FAKE_WORKER_CODE.
FAKE_CLAUDE = """#!/bin/sh
if [ -f RULES.md ]; then
  [ -n "$FAKE_PLAN_FAIL" ] && exit 3
  printf '%s' "$FAKE_NEXT" > next.json
  echo planned
else
  echo "${FAKE_WORKER_OUT:-all done}"
  exit "${FAKE_WORKER_CODE:-0}"
fi
"""


def iso(epoch):
    return datetime.fromtimestamp(epoch, timezone.utc).isoformat().replace("+00:00", "Z")


class Usage(unittest.TestCase):
    def write(self, limits):
        f = tempfile.NamedTemporaryFile("w", suffix=".json", delete=False)
        json.dump({"at": time.time() * 1000, "rateLimits": limits}, f)
        f.close()
        self.addCleanup(os.unlink, f.name)
        return f.name

    def test_reads_and_resets(self):
        now = time.time()
        path = self.write([
            {"kind": "five_hour", "percentUsed": 92, "resetsAt": iso(now + 600)},
            {"kind": "seven_day", "percentUsed": 99, "resetsAt": iso(now - 60)},
        ])
        u = orch.read_usage(path)
        self.assertEqual(u["five_hour"][0], 92)
        self.assertAlmostEqual(u["five_hour"][1], now + 600, delta=1)
        self.assertEqual(u["seven_day"][0], 0)  # window already reset

    def test_missing_or_broken(self):
        self.assertEqual(orch.read_usage("/nonexistent/usage.json"), {})
        path = self.write([{"kind": "five_hour", "percentUsed": "x"}, {"nokind": 1}])
        self.assertEqual(orch.read_usage(path), {})

    def test_wait_until(self):
        now = time.time()
        self.assertIsNone(orch.usage_wait_until({}, 90, 97))
        self.assertIsNone(orch.usage_wait_until({"five_hour": (89, now + 100)}, 90, 97))
        self.assertEqual(orch.usage_wait_until({"five_hour": (90, now + 100)}, 90, 97), now + 100 + 180)
        both = {"five_hour": (95, now + 100), "seven_day": (97, now + 5000)}
        self.assertEqual(orch.usage_wait_until(both, 90, 97), now + 5000 + 180)
        self.assertIsNone(orch.usage_wait_until({"seven_day": (96, now + 5000)}, 90, 97))


MEMORY_PRESSURE_OUT = """The system has 17179869184 (1048576 pages with a page size of 16384).

Stats:
Pages free: 32716
Swap I/O: 0

System-wide memory free percentage: 22%
"""


class Load(unittest.TestCase):
    def test_load_ok_edges(self):
        self.assertTrue(orch.load_ok(15.0, 10, 50, 1.5, 12))   # exactly at the limit is fine
        self.assertFalse(orch.load_ok(15.01, 10, 50, 1.5, 12))
        self.assertTrue(orch.load_ok(5, 10, 12, 1.5, 12))      # exactly the floor is fine
        self.assertFalse(orch.load_ok(5, 10, 11.9, 1.5, 12))
        self.assertTrue(orch.load_ok(5, 10, None, 1.5, 12))    # no memory reading
        self.assertTrue(orch.load_ok(99, 10, 50, 0, 12))       # factor 0 turns the load check off
        self.assertFalse(orch.load_ok(99, 10, 5, 0, 12))       # but not the memory one
        self.assertTrue(orch.load_ok(5, 10, 0, 1.5, 0))

    def test_parse_free(self):
        self.assertEqual(orch.parse_free_pct(MEMORY_PRESSURE_OUT), 22.0)
        self.assertEqual(orch.parse_free_pct("free percentage: 7.5%"), 7.5)
        self.assertIsNone(orch.parse_free_pct("nothing here"))
        self.assertIsNone(orch.parse_free_pct(None))

    def test_read_free_with_canned_output(self):
        class Done:
            stdout = MEMORY_PRESSURE_OUT
        seen = []

        def run(cmd, **kw):
            seen.append(cmd)
            return Done()
        self.assertEqual(orch.read_free_pct(run), 22.0)
        self.assertEqual(seen, [["memory_pressure"]])

        def missing(cmd, **kw):
            raise FileNotFoundError(cmd[0])
        self.assertIsNone(orch.read_free_pct(missing))

    def wait(self, readings, max_minutes=60, stop_after=None):
        it = iter(readings)
        naps = []

        def pause(seconds, o, u):
            naps.append(seconds)
            return "STOP file found" if stop_after is not None and len(naps) >= stop_after else None
        out = io.StringIO()
        with redirect_stdout(out):
            result = orch.wait_for_load(1.5, 12, max_minutes, Path("."), None, read=lambda: next(it), pause=pause)
        return result, naps, out.getvalue()

    def test_wait_calm(self):
        result, naps, out = self.wait([(2.0, 10, 50)])
        self.assertEqual(result, ("ok", None))
        self.assertEqual(naps, [])
        self.assertEqual(out, "")

    def test_wait_then_calm(self):
        result, naps, out = self.wait([(20.0, 10, 50), (3.0, 10, 8), (3.0, 10, 30)])
        self.assertEqual(result, ("ok", None))
        self.assertEqual(naps, [60, 60])
        lines = out.splitlines()
        self.assertEqual(len(lines), 3)
        self.assertIn("busy: load 20.00 on 10 cores, free memory 50%", lines[0])
        self.assertIn("free memory 8%", lines[1])
        self.assertIn("load back down after 2 min", lines[2])

    def test_wait_gives_up(self):
        result, naps, out = self.wait([(20.0, 10, 50)] * 10, max_minutes=3)
        self.assertEqual(result, ("high", None))
        self.assertEqual(len(naps), 3)
        self.assertIn("load still high after 3 min", out)

    def test_wait_stops(self):
        result, naps, _ = self.wait([(20.0, 10, 50)] * 10, stop_after=1)
        self.assertEqual(result, ("stop", "STOP file found"))


# (minute, swap used in MB) from ~/Developer/Orchestrator/load.log, 2026-12-22 14:42-14:58,
# with 2 to 5 workers running. 14:56 has no line.
LOG_SWAP = [(0, 13480.94), (1, 13027.44), (2, 13024.50), (3, 13436.00), (4, 12996.00),
            (5, 13161.56), (6, 13238.00), (7, 13000.88), (8, 13809.88), (9, 13585.88),
            (10, 13249.56), (11, 13129.56), (12, 13508.00), (13, 14486.31), (15, 14553.75),
            (16, 14113.75)]


# First swap reading of each minute in ~/Library/Logs/memguard.log, 2026-12-22
# 14:20-14:29: the burst in which swap ran from 11 GB to 16 GB and browsers were closed.
# (seconds after 14:00, GB used)
MEMGUARD_BURST = [(1226, 11.2), (1297, 11.4), (1343, 11.7), (1405, 11.5), (1457, 11.9),
                  (1530, 14.3), (1570, 14.3), (1648, 15.3), (1707, 16.1), (1754, 14.5)]


class Swap(unittest.TestCase):
    def test_replay_memguard_burst(self):
        # 1 and 2 GB hold from 14:25:30, as swap jumps to 14.3 GB; 3 GB only at
        # 14:27:28 with swap already at 15.3 GB. That is why the default is 2.
        def first_hold(limit_gb):
            history = []
            for t, gb in MEMGUARD_BURST:
                history.append((float(t), gb * 1024))
                _, rise = orch.swap_rise(history, float(t))
                if rise is not None and rise > limit_gb * 1024:
                    return t
        self.assertEqual(first_hold(1), 1530)
        self.assertEqual(first_hold(2), 1530)
        self.assertEqual(first_hold(3), 1648)

    def test_default_is_two(self):
        args = []
        orig = orch.wait_for_load
        orch.wait_for_load = lambda *a, **kw: (args.append(kw.get("max_swap_rise")), ("stop", "test"))[1]
        self.addCleanup(setattr, orch, "wait_for_load", orig)
        d = Path(tempfile.mkdtemp())
        (d / "RULES.md").write_text("r")
        with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
            orch.main(["--dir", str(d), "--handoffs", str(d / "h"), "--usage", str(d / "none.json")])
        self.assertEqual(args, [2])

    def test_sampler_feeds_history_and_skips_baseline(self):
        # Readings taken while workers ran give the next wait its baseline: no 30 s pause.
        history, clock = [], [0.0]
        readings = iter([13000, None, 13100, 13200])
        tick = orch.swap_sampler(history, read_swap=lambda: next(readings), clock=lambda: clock[0])
        for _ in range(4):
            tick()
            clock[0] += 60
        self.assertEqual(history, [(0.0, 13000), (120.0, 13100), (180.0, 13200)])
        clock[0] = 400.0  # the 0 s reading has left the 5-minute window
        tick_none = orch.swap_sampler(history, read_swap=lambda: None, clock=lambda: clock[0])
        tick_none()
        self.assertEqual(history, [(120.0, 13100), (180.0, 13200)])
        result, naps, out = self.wait([13250], history=history, start=410.0)
        self.assertEqual(result, ("ok", None))
        self.assertEqual(naps, [])

    def test_wait_or_kill_ticks_while_running(self):
        p = subprocess.Popen(["sleep", "0.35"])
        ticks = []
        code = orch.wait_or_kill(p, 10, tick=lambda: ticks.append(1), every=0.1)
        self.assertEqual(code, 0)
        self.assertGreaterEqual(len(ticks), 2)
        p = subprocess.Popen(["sleep", "5"], start_new_session=True)
        self.assertEqual(orch.wait_or_kill(p, 0.3, tick=lambda: None, every=0.1), -15)  # SIGTERM at the deadline
        self.assertEqual(orch.wait_or_kill(subprocess.Popen(["true"]), 5), 0)

    def test_parse(self):
        out = "vm.swapusage: total = 14336.00M  used = 13105.56M  free = 1230.44M  (encrypted)"
        self.assertEqual(orch.parse_swap_mb(out), 13105.56)
        self.assertEqual(orch.parse_swap_mb("used = 2.50G"), 2560)
        self.assertIsNone(orch.parse_swap_mb("nothing"))
        self.assertIsNone(orch.parse_swap_mb(None))

        def missing(cmd, **kw):
            raise FileNotFoundError(cmd[0])
        self.assertIsNone(orch.read_swap_mb(missing))

    def wait(self, swaps, max_minutes=60, rise=2, history=None, start=0.0):
        """Calm load and memory; swap readings from the list, last one repeated."""
        swaps = list(swaps)
        clock = [start]
        naps = []

        def pause(seconds, o, u):
            naps.append(seconds)
            clock[0] += seconds
            return None

        def read_swap():
            return swaps.pop(0) if len(swaps) > 1 else swaps[0]
        out = io.StringIO()
        with redirect_stdout(out):
            result = orch.wait_for_load(1.5, 12, max_minutes, Path("."), None, read=lambda: (2.0, 10, 50),
                                        pause=pause, max_swap_rise=rise, read_swap=read_swap,
                                        history=[] if history is None else history, clock=lambda: clock[0])
        return result, naps, out.getvalue()

    def test_steady_baseline_passes(self):
        # Today's 13-14.5 GB of swap, rising by up to 1.39 GB in 5 minutes, never blocks.
        history = [(m * 60.0, mb) for m, mb in LOG_SWAP[:-1]]
        result, naps, out = self.wait([LOG_SWAP[-1][1]], history=history, start=60.0 * LOG_SWAP[-1][0])
        self.assertEqual(result, ("ok", None))
        self.assertEqual(naps, [])

    def test_replay_log_never_blocks(self):
        history = []
        worst = 0
        for m, mb in LOG_SWAP:
            history.append((m * 60.0, mb))
            _, rise = orch.swap_rise(history, m * 60.0)
            worst = max(worst, rise or 0)
        self.assertAlmostEqual(worst, 14553.75 - 13129.56)  # 1.39 GB, at 14:57
        self.assertLess(worst, 2 * 1024)

    def test_first_call_takes_baseline(self):
        result, naps, out = self.wait([13000, 13100])
        self.assertEqual(result, ("ok", None))
        self.assertEqual(naps, [orch.SWAP_BASELINE_SECONDS])
        self.assertEqual(out, "")

    def test_fast_rise_blocks_then_settles(self):
        # 13 GB, then +3 GB within 30 s; it holds there and passes once the
        # low reading leaves the 5-minute window.
        result, naps, out = self.wait([13000, 16072])
        self.assertEqual(result, ("ok", None))
        self.assertEqual(naps[0], orch.SWAP_BASELINE_SECONDS)
        self.assertTrue(all(n == 60 for n in naps[1:]))
        self.assertGreaterEqual(len(naps) - 1, 4)
        first = out.splitlines()[0]
        self.assertIn("busy: load 2.00 on 10 cores, free memory 50%, swap 15.7 GB (+3.0 GB in 5 min)", first)
        self.assertIn("swap rise 2 GB", first)
        self.assertIn("load back down", out.splitlines()[-1])

    def test_off_flag(self):
        result, naps, out = self.wait([13000, 30000], rise=0)
        self.assertEqual(result, ("ok", None))
        self.assertEqual(naps, [])
        args = []
        orig = orch.wait_for_load

        def fake(*a, **kw):
            args.append(kw.get("max_swap_rise"))
            return "stop", "test"
        orch.wait_for_load = fake
        self.addCleanup(setattr, orch, "wait_for_load", orig)
        for flags in (["--no-swap-check"], ["--max-swap-rise", "3"]):
            d = Path(tempfile.mkdtemp())  # own folder each time: the lock outlives main()
            (d / "RULES.md").write_text("r")
            with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
                orch.main(["--dir", str(d), "--handoffs", str(d / "h"), "--usage", str(d / "none.json")] + flags)
        self.assertEqual(args, [0, 3.0])

    def test_max_wait_still_ends(self):
        # Swap keeps climbing 3 GB a minute: the wait gives up after max_minutes.
        climb = [13000 + 3072 * i for i in range(20)]
        result, naps, out = self.wait(climb, max_minutes=3)
        self.assertEqual(result, ("high", None))
        self.assertEqual(naps, [orch.SWAP_BASELINE_SECONDS, 60, 60, 60])
        self.assertIn("load still high after 3 min", out)

    def test_no_reading_is_not_held_against_it(self):
        result, naps, out = self.wait([None])
        self.assertEqual(result, ("ok", None))
        self.assertEqual(naps, [])


class Validate(unittest.TestCase):
    def setUp(self):
        self.home = Path(tempfile.mkdtemp()).resolve()
        for name in ("a", "b"):
            (self.home / name).mkdir()
        self.notes = self.home / "n.md"
        self.notes.write_text("# notes")

    def task(self, **kw):
        t = {"dir": str(self.home / "a"), "model": "sonnet", "notes": str(self.notes), "title": "T"}
        t.update(kw)
        return t

    def test_good(self):
        tasks, problems = orch.validate_tasks([self.task(), self.task(dir=str(self.home / "b"), model="opus")], self.home, 2)
        self.assertEqual(len(tasks), 2)
        self.assertEqual(problems, [])

    def test_bad(self):
        outside = tempfile.mkdtemp()
        bad = [
            self.task(dir=outside),
            self.task(dir=str(self.home)),
            self.task(dir=str(self.home / "missing")),
            self.task(model="haiku"),
            self.task(notes=str(self.home / "missing.md")),
            self.task(notes=str(self.home / "a")),
            "nope",
        ]
        tasks, problems = orch.validate_tasks(bad, self.home, 5)
        self.assertEqual(tasks, [])
        self.assertEqual(len(problems), len(bad))

    def test_shared_dir_and_cap(self):
        data = [self.task(), self.task(), self.task(dir=str(self.home / "b"))]
        tasks, problems = orch.validate_tasks(data, self.home, 1)
        self.assertEqual([t["dir"] for t in tasks], [str(self.home / "a")])
        self.assertEqual(len(problems), 2)

    def test_not_a_list(self):
        self.assertEqual(orch.validate_tasks({"dir": "x"}, self.home, 2)[0], [])


class LogFormat(unittest.TestCase):
    def test_line(self):
        task = {"dir": "/Users/me/Developer/app", "model": "sonnet", "notes": "/Users/me/.claude/handoffs/007-fix.md", "title": "Fix | bug"}
        line = orch.log_line(datetime(2027, 1, 2, 3, 4), task, 0, 41.6, "/Users/me")
        self.assertEqual(line, "- 2027-01-02 03:04 | ~/Developer/app | Fix / bug | sonnet | exit 0 | 42 min | ~/.claude/handoffs/007-fix.log")

    def test_usage_line(self):
        line = orch.usage_line(datetime(2027, 1, 2, 3, 4), {"five_hour": (12.0, None)})
        self.assertEqual(line, "- 2027-01-02 03:04 | usage: five_hour 12%")

    def test_hit_limit(self):
        with tempfile.NamedTemporaryFile("w", suffix=".log", delete=False) as f:
            f.write("lots of work\nClaude AI usage limit reached|1797967040\n")
        self.addCleanup(os.unlink, f.name)
        self.assertTrue(orch.hit_limit(f.name, 1))
        self.assertFalse(orch.hit_limit(f.name, 0))
        self.assertFalse(orch.hit_limit("/nonexistent.log", 1))


class Lock(unittest.TestCase):
    def test_second_copy_and_stale(self):
        d = Path(tempfile.mkdtemp())
        path = d / "x.lock"
        path.write_text(str(os.getppid()))  # a live process that is not us
        self.assertFalse(orch.take_lock(path))
        path.write_text("999999")  # dead pid: stale
        self.assertTrue(orch.take_lock(path))
        self.assertEqual(path.read_text(), str(os.getpid()))
        orch.drop_lock(path)
        self.assertFalse(path.exists())


class EndToEnd(unittest.TestCase):
    """Runs main() with a fake HOME and a fake claude on PATH."""

    def setUp(self):
        self.home = Path(tempfile.mkdtemp()).resolve()
        self.orch = self.home / "Developer/Orchestrator"
        self.orch.mkdir(parents=True)
        (self.orch / "RULES.md").write_text("rules")
        self.proj = self.home / "Developer/app"
        self.proj.mkdir()
        self.handoffs = self.home / ".claude/handoffs"
        self.handoffs.mkdir(parents=True)
        self.notes = self.handoffs / "010-fix-thing.md"
        self.notes.write_text("# Fix thing")
        bindir = self.home / "bin"
        bindir.mkdir()
        (bindir / "claude").write_text(FAKE_CLAUDE)
        (bindir / "claude").chmod(0o755)
        self.saved = {k: os.environ.get(k) for k in ("HOME", "PATH", "FAKE_NEXT", "FAKE_PLAN_FAIL", "FAKE_WORKER_OUT", "FAKE_WORKER_CODE",
                                                     "RELAY_ORCHESTRATOR_DIR")}
        os.environ.pop("RELAY_ORCHESTRATOR_DIR", None)
        os.environ["HOME"] = str(self.home)
        os.environ["PATH"] = f"{bindir}:{os.environ['PATH']}"
        os.environ["FAKE_NEXT"] = json.dumps([{"dir": str(self.proj), "model": "sonnet", "notes": str(self.notes), "title": "Fix thing"}])
        self.saved_read_load = orch.read_load
        orch.read_load = lambda: (1.0, 10, 50.0)  # a calm machine, whatever the real one is doing
        self.saved_baseline = orch.SWAP_BASELINE_SECONDS
        orch.SWAP_BASELINE_SECONDS = 0  # no real waiting in tests

    def tearDown(self):
        orch.read_load = self.saved_read_load
        orch.SWAP_BASELINE_SECONDS = self.saved_baseline
        for k, v in self.saved.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v

    def run_main(self, *args):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = orch.main(list(args))
        orch.drop_lock(self.orch / "orchestrate.lock")
        return code, out.getvalue() + err.getvalue()

    def test_dry_run_once(self):
        code, out = self.run_main("--dry-run", "--once")
        self.assertEqual(code, 0, out)
        lines = (self.orch / "LOG.md").read_text().splitlines()
        self.assertRegex(lines[0], r"^- \d{4}-\d\d-\d\d \d\d:\d\d \| ~/Developer/app \| Fix thing \| sonnet \| exit dry-run \| 0 min \| ~/.claude/handoffs/010-fix-thing.log$")
        self.assertRegex(lines[1], r"\| usage: no reading$")
        self.assertFalse(self.notes.with_suffix(".log").exists())  # nothing launched
        self.assertFalse((self.orch / "orchestrate.lock").exists())

    def test_orchestrator_dir_from_env(self):
        other = self.home / "elsewhere"
        other.mkdir()
        (other / "RULES.md").write_text("rules")
        (self.orch / "RULES.md").unlink()  # the default folder would now fail
        os.environ["RELAY_ORCHESTRATOR_DIR"] = str(other)
        code, out = self.run_main("--dry-run", "--once")
        orch.drop_lock(other / "orchestrate.lock")
        self.assertEqual(code, 0, out)
        self.assertTrue((other / "LOG.md").exists(), out)

    def test_dir_flag_beats_env(self):
        os.environ["RELAY_ORCHESTRATOR_DIR"] = str(self.home / "missing")
        code, out = self.run_main("--dry-run", "--once", "--dir", str(self.orch))
        self.assertEqual(code, 0, out)
        self.assertTrue((self.orch / "LOG.md").exists(), out)

    def test_once_runs_worker(self):
        os.environ["FAKE_WORKER_OUT"] = "Claude AI usage limit reached|123"
        os.environ["FAKE_WORKER_CODE"] = "1"
        code, out = self.run_main("--once")
        self.assertEqual(code, 0, out)
        self.assertIn("usage limit", self.notes.with_suffix(".log").read_text())
        log = (self.orch / "LOG.md").read_text()
        self.assertIn("| exit 1 |", log)
        self.assertIn("stopped on limit", log)
        self.assertEqual(json.loads((self.orch / "last-reports.json").read_text()), [str(self.notes.with_suffix(".log"))])

    def test_load_flags(self):
        seen = []
        saved = orch.wait_for_load
        orch.wait_for_load = lambda *a, **kw: (seen.append(a[:3]), ("ok", None))[1]
        try:
            code, out = self.run_main("--once", "--max-load-factor", "2", "--min-free-mem", "5", "--load-wait-minutes", "10")
            self.assertEqual(code, 0, out)
            self.assertEqual(seen, [(2.0, 5.0, 10.0)])
            seen.clear()
            self.run_main("--once")
            self.assertEqual(seen, [(1.5, 12.0, 60.0)])
            seen.clear()
            self.run_main("--dry-run")  # launches nothing, so no wait
            self.assertEqual(seen, [])
        finally:
            orch.wait_for_load = saved
        out = io.StringIO()
        with redirect_stdout(out), self.assertRaises(SystemExit):
            orch.main(["--help"])
        for flag in ("--max-load-factor", "--min-free-mem", "--load-wait-minutes"):
            self.assertIn(flag, out.getvalue())

    def test_high_load_runs_one_worker(self):
        other = self.home / "Developer/other"
        other.mkdir()
        notes2 = self.handoffs / "011-other.md"
        notes2.write_text("# Other")
        os.environ["FAKE_NEXT"] = json.dumps([
            {"dir": str(self.proj), "model": "sonnet", "notes": str(self.notes), "title": "Fix thing"},
            {"dir": str(other), "model": "sonnet", "notes": str(notes2), "title": "Other"}])
        orch.read_load = lambda: (99.0, 10, 50.0)
        code, out = self.run_main("--once", "--load-wait-minutes", "0")
        self.assertEqual(code, 0, out)
        self.assertIn("going on with one worker", out)
        self.assertIn("over the limit of 1 workers", out)
        log = (self.orch / "LOG.md").read_text()
        self.assertIn("load still high after 0 min; running one worker", log)
        self.assertTrue(self.notes.with_suffix(".log").exists())
        self.assertFalse(notes2.with_suffix(".log").exists())

    def test_planner_failure(self):
        os.environ["FAKE_PLAN_FAIL"] = "1"
        code, _ = self.run_main("--once")
        self.assertEqual(code, 1)
        self.assertIn("planner exited 3", (self.orch / "LOG.md").read_text())

    def test_stop_and_lock(self):
        (self.orch / "STOP").write_text("")
        code, out = self.run_main()
        self.assertEqual(code, 0)
        self.assertIn("STOP", out)
        (self.orch / "STOP").unlink()
        (self.orch / "orchestrate.lock").write_text(str(os.getppid()))
        code, out = self.run_main("--once")
        self.assertEqual(code, 1)
        self.assertIn("another copy", out)
        (self.orch / "orchestrate.lock").unlink()

    def test_until_passed(self):
        code, out = self.run_main("--until", "2020-01-01")
        self.assertEqual(code, 0)
        self.assertIn("--until", out)


if __name__ == "__main__":
    unittest.main()
