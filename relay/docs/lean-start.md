# Lean start for workers

A worker started by `relay-run` sends about 27,200 tokens in its first request before it has done anything, and every later request re-reads them. With `RELAY_LEAN=1` the same start is 11,800 tokens. I measured both on 30 December 2026 with Claude Code 2.1.352, running `claude -p "Reply with the word ok" --model sonnet` from an empty scratch folder and adding input, cache-creation and cache-read tokens from the `usage` in the result.

| Start | Tokens | What the worker loses |
|---|---|---|
| Normal (what `relay-run` does without `RELAY_LEAN`) | 27,188 | nothing |
| `--exclude-dynamic-system-prompt-sections` | 26,901 | nothing, but it only moves text out of the cached prefix |
| `--disable-slash-commands` | 24,795 | every skill, including plain-writing, so it's no use |
| `--strict-mcp-config` | 28,977 | MCP servers other than relay's own, and it costs more |
| `--tools "Bash,Read,Edit,Write,Glob,Grep,Skill"` | 15,786 | the other built-in tools; agent-chrome's 15 tools then load in full |
| `--strict-mcp-config --tools "Bash,Read,Edit,Write,Glob,Grep,Skill"` | 13,278 | MCP servers and the other built-in tools |
| the same with WebSearch and ToolSearch in place of Glob and Grep | 12,533 | as above |
| `--strict-mcp-config --tools "Bash,Read,Edit,Write,Skill"` (the lean start) | 11,782 | as above |
| the lean start plus `--mcp-config` with one server (agent-chrome) | 14,057 | as above, but that server is back |
| the lean start plus `--exclude-dynamic-system-prompt-sections` | 11,495 | as above |

`--strict-mcp-config` on its own goes the wrong way. With claude-artifacts gone, Claude Code turns on its built-in Artifact, ArtifactComments and ArtifactData tools, and with fewer MCP tools nothing gets deferred behind ToolSearch, so more is loaded in full. It only pays off together with `--tools`. `--bare` would be smaller still, but it skips plugin hooks, so plainspoken, workbench and relay's routing would all stop, and it only signs in with an API key. Glob and Grep cost 1,500 tokens and workers search with Bash anyway, so I left them out.

The plugins all still load in the lean start: the init message lists the same plugins and 17 skills, and relay's own MCP tools (escalate, handoff, usage) stay because relay registers them itself. The connectors (Gmail, Calendar, Drive) and agent-chrome are dropped. What a worker loses is Agent with its subagents and web-fetch, WebSearch, Monitor, cron and the worktree tools. A notes file can add any of them back with a `Tools:` line.

I ran a small real task through the lean path: load plain-writing, add a paragraph to a README in a scratch repo, run `prose-check` and commit. The worker followed its notes, loaded the skill, committed, and relay's tag moved it to Sonnet as usual. Its first request was 12,288 tokens.

Worker sessions of 15 to 25 minutes from the last nine days made a median of 66 requests (between 26 and 132). Saving 15,400 tokens on each is about a million tokens per worker. Most of them would have been cache reads at a tenth of the price, so the cost saving is closer to 100,000 full-price input tokens per worker, plus a smaller cache write at the start.
