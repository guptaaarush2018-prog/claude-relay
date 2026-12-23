# Proposed CLAUDE.md trims, 22 December 2026

These are proposals only. I didn't edit the real files, since other workers are in those folders and whether to adopt a trim is the user's call. To adopt one, copy the proposed file over the original.

Token counts are characters divided by 4, the same estimate `startup-context.md` uses. I didn't run a probe session to count them exactly.

| File | Before | After | Saved per session |
|---|---|---|---|
| `New-browser/CLAUDE.md` → `nimbus-CLAUDE.proposed.md` | 12,672 chars, about 3,200 tokens | 4,095 chars, about 1,000 | about 2,100 |
| `Yeet Arena/CLAUDE.md` → `yeet-arena-CLAUDE.proposed.md` | 11,505 chars, about 2,900 | 5,735 chars, about 1,400 | about 1,400 |
| `Stickman-Battles/.claude/CLAUDE.md` → `stickman-dot-claude-CLAUDE.proposed.md` | 9,335 chars, about 2,300 | 5,062 chars, about 1,300 | about 1,100 |

Stickman's root `CLAUDE.md` (3,110 chars) is already short and all rules, so I left it alone. Its larger cost is memory: `MEMORY.md` is 6,882 characters (about 1,700 tokens) and loads every session. Trimming that index is the next step there, but memory belongs to the user's working notes, so I didn't propose a version.

Every rule and caution is kept. What I cut:

**Nimbus**
- The route list under "Driving the browser" (about 2,800 chars). `nimbus help` prints the same list with arguments, so it now points there. Kept: the user's tabs are off limits, mutating routes return 409 while the user has control, refs reset on each snapshot, `handoff` and `window-shot`.
- The roadmap. It's history: all six steps are done.
- Feature descriptions the code shows: the QoL list, keyboard shortcuts, how Focus mode and the dev tools work, where each store writes its JSON, dialog and pointer-lock plumbing. The source map is now one line per file.
- Kept every trap: no password routes, `tab.webView` across awaits, `Tab.open` and `URLResolver.makeURL`, `runJS`, no KVC on SPI, no Keychain reads on the main thread, `hostWindow`, `closeAgentBrowser()`, the detached inspector, the Chrome folder grant, the `/focus-filter` contract, the keychain prompt on rebuild, and how to test on a copy.

**Yeet Arena**
- The long vision prose and the separate "avoid drifting into" list, which repeated the pillars. The pillars, the current direction and the five-question design check stay.
- Survival round details the code holds (starter counts, the intruder guard, mid-round join handling in party mode).
- The "Inspect, design check, plan..." workflow line, which repeated the report rules below it, and the per-model role list, shortened to the rules that matter (Opus decides, no two agents on one file, no delegated product decisions).
- Kept: director approval for mode changes and the listed topics, the warning-time fairness rule, `KnockbackService.send`, `INCOMPATIBLE`, wind, the launch-pad prototype, the save-data lock rule, no commit or push without approval, the Rojo safety rules, client/server trust, the checks, and "never claim gameplay works without running it".

**Stickman `.claude/CLAUDE.md`**
- Lines that repeat the root file (patch don't replace, load order, `dealDamage`).
- The font list. `docs/style-guide.md` holds the same type system, and the rule that canvas code uses the `FONT_*` constants stays.
- The installed-plugins paragraph, which the session's own skill list already shows, and dated notes ("Nov 21 2026", "merged from FABLE_BEHAVIOR_PROMPT.md").
- Shorter wording throughout. Every role rule, delegation limit, testing rule and dependency ban is still there.

## Why Yeet Arena starts larger than its CLAUDE.md explains

Two things load only in that folder, and neither is CLAUDE.md:

1. **A project-scoped MCP server, `Roblox_Studio`**, set in `~/.claude.json` under the Yeet Arena project. It adds 46 tools (`execute_luau`, `screen_capture`, `generate_mesh` and others) to the deferred tool list and adds its own server instructions. In the 2.1.352 session logs, Yeet Arena's deferred-tools note is 8,506 characters against New-browser's 3,736, and its MCP instructions are 4,142 against 3,592.
2. **The `roblox-dev` plugin**, turned on only in `Yeet Arena/.claude/settings.local.json`. It adds 10 skills and a `roblox-reviewer` agent. Yeet Arena's skill list is 8,540 characters against New-browser's 5,314, and its agent list 6,744 against 6,422.

Together that's about 9,000 more characters in the logged notes, roughly 2,300 tokens. The rest of the gap is likely the full schemas of whatever Roblox tools load up front, which the logs don't show. Yeet Arena's instructions note is actually 2,000 characters smaller than New-browser's, so CLAUDE.md isn't the cause.

Both are in use: the project memory says Claude syncs and playtests through the Studio MCP itself. So I wouldn't remove them. The cheap option is to turn `roblox-dev` off if its skills aren't used, which saves about 800 tokens a session. That's a settings change for the user to make.

Stickman Battles has a similar extra: `.claude/settings.local.json` turns on the `superpowers` plugin there, which adds its skills to the list.
