# relay

Claude Code re-reads the whole conversation on every step. That's fine for the first twenty minutes, but by the afternoon each small edit is dragging 200k tokens of old context behind it.

I kept running into my usage limit because of this, so I wrote relay. It's a Claude Code plugin that does three things:

**It hands off before the context gets heavy.** Around 100k tokens, Claude is told to find a good stopping point and write itself a short note: the goal, what's done, which files matter and what comes next. When the turn ends, relay swaps the conversation for that note and carries on in the same tab. You don't have to press anything.

**It picks the model for you.** Haiku reads your first prompt and sends clear, low-risk work to Sonnet. Everything else stays on Opus, including anything it isn't sure about. If a Sonnet session turns out harder than it looked, it moves itself up.

**It warns you when something else is using your limit.** The 5-hour limit covers your whole account, but the logs only cover this computer. When 10 or more points of the limit have no local work behind them, relay tells you, so you can look for a session on another device or in the cloud.

## Setup

You need Claude Code with support for plugin hook modules. I use it in the VS Code extension on a Mac, on version 2.1.353. On 2.1.133 the plugins don't load, so update first if `/relay` is an unknown command.

Inside Claude Code, run:

```
/plugin marketplace add guptaaarush2018-prog/claude-relay
/plugin install relay@claude-tools
/reload-plugins
```

Then type `/relay`. If it answers with a route and a context size, you're set. Routing only kicks in when your session model is Opus, so if you've picked something else, relay leaves it alone.

## Commands

| Command | What it does |
|---|---|
| `/relay` | Shows the current route, context size and how much of the 5-hour limit this computer explains |
| `/relay sonnet` or `/relay opus` | Sets the model for this session |
| `/relay auto` | Decides again on your next prompt |
| `/relay off` | Turns routing and reminders off for this session |

## What it could save

About 60% of my own usage was Claude re-reading old context. When I took about five weeks of my session logs and simulated a handoff at 100k tokens, total usage came out roughly **19 to 30% lower**.

```mermaid
xychart-beta
    title "Total usage over five weeks of my logs (no handoffs = 100)"
    x-axis ["No handoffs", "Handoff at 100k, best case", "Handoff at 100k, worst case"]
    y-axis "Relative usage" 0 --> 100
    bar [100, 70, 81]
```

The chart just redraws the 19 to 30% range from the sentence above: 100 minus 30 is 70, and 100 minus 19 is 81. Those two numbers are the only results of the simulation kept in this repo. The script and the logs it read aren't here, and the 50k run below isn't charted because no number for it was kept.

That's a simulation on one person's logs, so treat it as a rough guide. Long sessions gain the most, and sessions that never reach 100k gain nothing from handoffs. The model routing comes on top of that and isn't in the number: easy sessions run on Sonnet, minus one tiny Haiku call to make the choice.

You might think an earlier handoff would save more. I tried 50k, and it cost more, because every fresh start has to load the system prompt, tools and project notes again.

The swap itself doesn't cost a model call. It goes through `/compact`, but relay answers with the note Claude already wrote, so there's no separate summary to pay for.

## Good to know

- The new context only knows what's in the note. Every note is also saved in `~/.claude/handoffs/`, so you can go back and check one.
- Changed your mind about a handoff? Stop the turn before it ends and nothing gets swapped.
- Claude can split an easy side job into its own tab. You have to press Enter to start that one, since VS Code links can only fill in the prompt. Outside VS Code you get a prompt to paste.
- The model picker keeps saying Opus even while relay is using Sonnet. Trust `/relay`.
- The leak alarm is an estimate. It needs Python 3, reads your local session logs and sends nothing anywhere. Deleted logs look like outside usage. It starts from what a Pro limit is worth, so on a bigger plan it can miss leaks until it has seen a busy window.
- The limits and routing rules are constants at the top of [`relay/hooks/register.ts`](relay/hooks/register.ts). Edit them, then run `/reload-plugins`.

To turn it off everywhere: `claude plugin disable relay@claude-tools`

## Running while you are away

When I'm away for a while I still want work on my projects to move, but a single long session would spend most of the limit re-reading itself. So `relay-orchestrate` runs short sessions in a loop instead. Each cycle starts a fresh planning session in `~/Developer/Orchestrator`, which reads `RULES.md`, `PROJECTS.md` and the reports from the last cycle, updates the project list and writes handoff notes for up to two tasks. The script checks the list, runs each task with `relay-run` on a different project and waits for them to finish. It pauses when the 5-hour limit reaches 90% or the weekly one reaches 97%, and picks up again after the reset.

Before the first run, make the folder and put a `RULES.md` in it that says what workers may and may not do, including any projects that are out of scope. The script won't start without it. Add a `PROJECTS.md` with your projects and their open tasks, which the planner reads and keeps up to date. The script also needs Python 3 and the `claude` command on your PATH, and the command below runs it from a clone of this repo.

The folder is `~/Developer/Orchestrator` unless you set `RELAY_ORCHESTRATOR_DIR` or pass `--dir`, and `--dir` wins if you use both. The paths below use the default.

Start it from a terminal and leave it running:

```
nohup relay/bin/relay-orchestrate --until 2027-01-12 > ~/Developer/Orchestrator/orchestrate.out 2>&1 &
```

To stop it, run `touch ~/Developer/Orchestrator/STOP`. It stops before the next cycle and lets running workers finish, so delete the file before you start it again. Every worker gets a line in `~/Developer/Orchestrator/LOG.md` with its project, model, exit code, minutes and the path of its full log. Try `--dry-run` first: it plans one cycle and logs what it would run without starting any workers. See `--help` for the other options.

Workers start with everything I have loaded, which is about 27,000 tokens that every step re-reads. Set `RELAY_LEAN=1` before starting the orchestrator and `relay-run` starts each worker with only Bash, Read, Edit, Write and Skill, and no MCP servers apart from relay's own. That brings the first request down to about 11,800 tokens, and the plugins and their hooks still work. If a task needs more, its notes can say so on a line of its own, such as `MCP: Roblox_Studio` or `Tools: WebSearch, Agent`. The server is looked up in the project's `.mcp.json` and in `~/.claude.json`, and if it isn't found the worker gets the normal start. `relay-run --dry-run DIR MODEL NOTES` prints the command without running it. The measurements are in [`relay/docs/lean-start.md`](relay/docs/lean-start.md).

A worker that hits the context limit hands off with kind "continue" like any other session, but under `claude -p` that used to go nowhere. In a tab, relay swaps the conversation for the notes with `/compact` and then submits a new prompt once the turn ends. A `-p` run has no prompt box: it exits as soon as its one prompt's turn is done, so the compaction ran and the follow-up prompt never did, and the notes were left on disk while `relay-run` reported success. Now `relay-run` gives each worker a file of its own in `RELAY_NEXT`. The handoff tool writes the new notes' model and path there, and tells the worker that `relay-run` will carry on. When the worker exits 0, `relay-run` starts a fresh session on those notes in the same folder with the same lean settings, and its log goes beside the new notes. It does this at most `RELAY_MAX_CONTINUES` times (3 by default). If a handoff is still waiting past that, it exits 3 and prints the notes it didn't run. A session that fails stops the chain with its own exit code. Each session gets an empty stdin, because `claude -p` adds stdin to its prompt and the first test run showed a continuation reading the first task's text there and doing it again. `relay-run` returns only after the last session, so the END line in `LOG.md` comes after it too.

A "branch" handoff in a worker used to go nowhere too. With start "user" the tool asked for a prompt to be pasted into a new tab, which nobody was there to do, and with start "auto" it started a detached `relay-run` that `dispatch` never saw, so the END line could land while the branch was still working and its exit code was lost. Now `relay-run` also gives each session a file in `RELAY_BRANCHES`, and the tool appends the branch's model, folder, notes and title there instead, whatever the start value. When the main chain (the first session and its continuations) is done, `relay-run` runs each queued branch in its own fresh session, in the branch's folder and on its model, with the same lean settings. I run them one at a time rather than beside the main chain, because the Mac has 16 GB and is already deep in swap. A branch can continue or branch again, so `RELAY_MAX_SESSIONS` (4 by default) caps the extra sessions one call starts, continuations and branches together; `RELAY_MAX_CONTINUES` still works as the old name for it. Past the cap `relay-run` exits 3 and prints every notes file it didn't run. A failing session ends its own chain and the branches it queued are skipped, but the other queued branches still run, and `relay-run` exits with the first non-zero code and names the notes that failed. Outside `relay-run`, or under an older one that sets only `RELAY_NEXT`, branches work as before. One leak is still open: a `claude -p` started from a worker's Bash inherits both variables and could write into its parent's files.

# workbench

A second plugin in this repo. It gives Claude four commands that each do a several-step job in one step, because every extra step re-reads the conversation. You can run them yourself too, from `workbench/bin`.

| Command | What it does |
|---|---|
| `code-find NAME...` | Shows the full definition of a function or class, and everywhere it's used |
| `code-edit` | Makes many exact edits across files at once, then checks syntax. If one edit doesn't match, nothing is written |
| `web-check DIR` | Starts a web project, takes pictures of its pages, reports errors and stops the server |
| `media-check FILE` | Reports a video's transcript, pace, pauses, loudness, muffled parts and key frames |

Add `-h` to any of them for the options.

Install it with `/plugin install workbench@claude-tools`. `code-find` and `code-edit` only need Python 3. `web-check` also needs `uv` and my Nimbus browser. `media-check` needs `uv`, `ffmpeg` and an Apple silicon Mac, and it downloads its speech model the first time.

To run the tests: `python3 -m unittest discover workbench/tests`

# plainspoken

Claude's writing is usually correct, but it still reads like a model wrote it. I wanted to know why, so I compared its default writing with writing published before language models existed: essays by Joel Spolsky, Paul Graham, Rob Pike and Julia Evans, and commit messages and PR descriptions from ripgrep and Go.

The obvious tells weren't the problem. Claude already avoided em dashes and words like "delve". The real gaps were rhythm, voice and structure. Its sentences were short and all about the same length, while the human writers let a sentence run to 30 or 40 words when the thought needed it. It almost never said "I", while they said it about 16 times per 1,000 words. And a third of its lines were bullets, with headers even in a short PR, while the human PRs and commits were plain paragraphs.

plainspoken has two parts. The `plain-writing` skill holds the rules that came out of that comparison, with before-and-after examples, and Claude loads it before writing a README, PR, commit message, doc or email. The `prose-check` command flags what's left: stock phrases, inflated words, sentences of the same length, bullets and headers in short text, and lists of three.

```
prose-check README.md
prose-check - < draft.txt
```

When I ran it on the human samples it mostly flagged dashes, which real writers do use. On Claude's defaults it flagged the structural habits above. After following the rules, Claude's rewrites came out clean and landed in the human range on most measures. The one that's still short is sentence variety: the spread of sentence lengths went from 6 to 13, against 16 to 18 for the human writers.

Install it with `/plugin install plainspoken@claude-tools`. It needs Python 3. To run the tests: `python3 -m unittest discover plainspoken/tests`
