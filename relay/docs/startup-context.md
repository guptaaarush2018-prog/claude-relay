# Startup context

A fresh session on this machine sends about 27,000 tokens before it has done anything. Most of that is Claude Code's own tool definitions, which I can't change from settings. The part that varies is the project's CLAUDE.md and memory, which add up to another 10,500 tokens in the larger projects.

I measured this on 22 December 2026 with Claude Code 2.1.352 and the user's normal settings: relay, workbench, plainspoken, feature-dev, frontend-design and code-simplifier enabled, and the claude-artifacts and relay MCP servers loaded. Totals come from the `usage` of the first request, counting input, cache writes and cache reads together. I got them two ways. First I read the first request of every session logged in the last three days, which cost nothing. Then I ran seven one-line `claude -p "Reply with the word ok." --model sonnet` probes in an empty folder, each with one part switched off, and took the differences.

| Piece | Tokens | How I got it |
|---|---|---|
| Built-in tool definitions, all together | 19,800 | full probe (27,183) minus `--tools ""` (7,427) |
| of which Bash, Read, Edit and Write | 4,100 | `--tools "Bash,Read,Edit,Write"` (11,527) minus `--tools ""` |
| of which Agent and its list of agent types | 2,800 | adding Agent to the four above (14,371) |
| of which the skill list | 2,400 | full probe minus `--disable-slash-commands` (24,790) |
| of which the rest (ToolSearch with its deferred list, Skill, Grep, WebFetch and others) | 10,400 | what's left |
| Project CLAUDE.md and MEMORY.md | 0 to about 10,500 | session logs, compared with a project that has neither |
| System prompt, environment, memory rules, MCP instructions and the MCP tools that load up front | about 6,700 | the `--tools ""` probe minus the pieces below |
| `~/.claude/CLAUDE.md` (1,603 characters) | about 400 | characters divided by 4 |
| workbench and plainspoken SessionStart notes (973 characters) | about 250 | characters divided by 4 |

The logs show how much the project matters. A session in an empty folder started at 27,542 tokens and ones in Claude-Tools, Robotics-Practice and Book-Business at about 28,000, since they have no CLAUDE.md or memory. Pixel Pioneers Arcade starts at 32,500 because of a 2,900-character MEMORY.md. New-browser starts at 35,000 and Yeet Arena at 38,500, each with a CLAUDE.md of about 11,500 characters, and Stickman Battles at 38,200 with a 12,400-character CLAUDE.md plus 6,900 characters of memory. Yeet Arena's jump is bigger than its CLAUDE.md alone explains, and I didn't find out why. Sessions earlier today on 2.1.354 started 2,000 to 5,000 tokens higher than the same projects on 2.1.352.

One result went the wrong way. Turning MCP servers off with `--strict-mcp-config` raised the total to 31,936, and blocking only claude-artifacts raised it to 30,513. My guess is that with fewer MCP tools the total falls under the threshold for deferring tools, so built-in tools that are normally deferred get loaded in full. I haven't confirmed it, but it means removing claude-artifacts would not save anything.

Today's worker sessions read 16,500 to 18,600 tokens of that first request from cache, because sessions that start close together share the same prefix. Those tokens cost a tenth of the normal price, so the real cost of starting up is lower than the totals above.

If I were trimming, I'd start with the three long project CLAUDE.md files (New-browser, Yeet Arena, Stickman Battles), which cost 7,000 to 10,000 tokens a session each. After that, background workers could run with a shorter `--tools` list, which would cut about 15,600 tokens (27,183 against 11,527 in the probes) for workers that only need Bash, Read, Edit and Write. That would be a change to `relay-run`, which I didn't touch because the orchestrator is using it. Turning off feature-dev, frontend-design and code-simplifier would save a few hundred tokens of the skill list and agent types at most. I didn't change any settings, and the handoff limit is unchanged.
