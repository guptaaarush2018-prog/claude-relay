# Yeet Happens: project rules

The human is the **project director** and has final authority over scope, product direction and acceptance. Do not silently change the concept, rules, controls or scope.

## Vision (read first)
A **casual, social physics party game**. The target reaction is "WHAT JUST HAPPENED?!": surprise and laughter, never anger or feeling cheated. Not a hardcore survival game, a competitive skill game, an obstacle course, a grind, or the old launch-pad aim/charge loop. Inspirations: *Ultimate Chicken Horse*, *Natural Disaster Survival*.

Pillars: funny beats difficult; surprise entertains; chaos, not unfairness; physics between players is the main source of humor; someone joining for five minutes gets it at once; the moment beats winning.

Direction since 2026-12-20 (Claude has creative control): players should have fun and come back the next day, alone or with friends. Everyone has the YEET glove punch. Labelled bots fill to `GameConfig.BOTS.fillTo` and leave as players join. Each round has a "who yeeted who" feed and one silly award per player. Returns are cosmetic and gentle (gloves by points, three daily goofy goals): no streaks, no loss for missing a day, no gameplay advantage. Survival is one mode, not the identity.

**Design check** for every mechanic, event, mode or tuning change: funny or memorable? fun with friends and with strangers? humorous chaos, not frustrating randomness? understood in seconds? party-game identity? If it fails, say why instead of building it.

## Modes (change only with director approval)
Loop: Intermission (waits for a live player) → Countdown → Playing (timed) → Results → repeat. `GameConfig.PARTY_MODE` picks the rules; no in-game selector yet.
- **Party (default):** unlimited respawns, no elimination, a fall only bumps the YEETED counter. Round runs the full timer unless everyone leaves. Results list everyone with an award; no winners. Bots and shoving exist only here.
- **Survival (`PARTY_MODE = false`, kept for a later mode; keep it working):** 3 lives, a fall costs one, 0 lives sends you to the spectator gallery, round ends at one or zero players left or time up, mid-round joiners wait in the gallery.
- `RoundService.registerFall` is the single place falls are counted (both modes). Respawn has spawn protection.
- Tuning numbers live in `src/shared/GameConfig.lua` and `EventConfig.lua`; don't copy them into docs or comments.

## Events and physics
Read `docs/events-and-knockback.md` before touching events, wind, launches, the glove, bots or their tuning.
- Every event gives at least `EventConfig.MIN_WARNING_TIME` of visible warning.
- The server decides all outcomes. Every launch goes through `KnockbackService.send`; never fire the remote directly.
- Events that touch the same thing (gravity, WalkSpeed, cover) go in `EventConfig.INCOMPATIBLE`.
- Don't "upgrade" wind to forces; it was tested and rejected.
- The dormant launch-pad prototype stays in the repo: don't delete it or make it the main loop.

## Architecture
Rojo maps `src/shared`, `src/server`, `src/client`; remotes and `RoundState` are in `default.project.json`. Look files up in `docs/architecture.md` before searching.

## Scope and data
Claude decides gameplay, events, tuning, UI and cosmetics. **Ask the director first** about money or trading, publishing settings, removing a mode, persistent competitive leaderboards, streaks, or large frameworks.
Saved data: `User_<UserId>` in `PlayerData_v1`, saved by adding session gains with `UpdateAsync`, so a failed load can't wipe progress. That holds only while nothing can be spent or traded: add a session lock before either.
**Never commit or push without explicit director approval.**

## Engineering
- Before editing: check the working tree and preserve uncommitted changes; read `default.project.json`; don't replace it or reorganize folders without clear need; don't overwrite or delete files without inspecting them; add no dependencies; extend existing systems. If the repo isn't set up as expected, stop and explain.
- Client owns input, camera, local visuals, UI. Server owns validation and every gameplay outcome. Never trust client values; clamp numbers; check for a live character. Keep remotes few and clearly named. One player's state must never affect another's character. Accepted trade-off: knockback and wind run client-side, bounded by the chain caps.
- Don't destroy or permanently alter character joints. Every temporary state needs a recovery path (death, respawn, character swap, leaving, interrupted events). Bound forces in config. Avoid per-frame server work.
- Small modules, config in Config modules, comments only for non-obvious behavior, clean up connections and instances, never swallow errors. Match the style (tabs, `stylua.toml`, Luau types).
- Delegation: Opus owns decisions, integration and review; subagents get bounded tasks with paths and expected output; never have two agents edit the same files; never delegate product decisions.

## Checks
- `rojo build default.project.json -o <file>.rbxlx` and `stylua --check src`. There is no test suite; don't invent commands.
- Never claim gameplay works without running it, and say which test you ran (automated, single-player, multi-client). Verify synced sources in Studio. Read `docs/testing.md` before any Studio sync or test.

## Reports
Before major changes say what you found, what you'll change and the risks. Ask the director only when a decision materially affects scope, player experience or architecture; otherwise take the smallest reversible choice and explain it. Give the director exact Studio test steps. Final reports list files changed, behavior done, checks run, known issues and the next priority.
