# Swap gate: checking the 2 GB default

I replayed two real logs from 2026-12-22 through the gate's own logic (`swap_rise`: rise over the lowest reading in the last 5 minutes, with a baseline at least 30 s old) to see when 1, 2 or 3 GB thresholds would have held workers back. The default stays at 2 GB, because it caught every fast climb in the memguard log while never tripping on the orchestrator's own runs.

The two logs are `~/Developer/Orchestrator/load.log` (26 lines, one a minute from 14:42 to 15:10, with 1 to 5 workers running and swap at 12.1 to 14.2 GB) and `~/Library/Logs/memguard.log` (940 swap readings from 00:00 to about 15:10, 125 browser closes). Memguard only logs when something happens, so its readings are uneven and only 279 minutes have a rise to judge. The script is a scratch file and wasn't kept; the numbers below are what it printed.

| Threshold | load.log: minutes held | memguard: minutes held (spells) | memguard: closes with a hold in the 5 min before |
|---|---|---|---|
| 1 GB | 2 of 25 (14:55, 14:57) | 62 of 279 (23) | 56 of 125 |
| 2 GB | 0 of 25 | 17 of 279 (7) | 30 of 125 |
| 3 GB | 0 of 25 | 4 of 279 (2) | 16 of 125 |

At 1 GB the gate would have held twice during ordinary relay work, when swap went from 13.1 to 14.5 GB with five workers running and nothing was wrong, and it holds in 23 separate spells in the memguard log. That's too jumpy. At 3 GB it misses most of the fast climbs (00:18, 09:30, 10:37, 11:35) and in the 14:20 burst it only holds at 14:27:28, when swap is already 15.3 GB. At 2 GB it holds at 14:25:30, as swap jumps from 11.9 to 14.3 GB, two minutes earlier. The test `test_replay_memguard_burst` uses those readings as a fixture.

The memguard closes that killed Epoch's playtests mostly happened at a steady 6.5 to 9.8 GB of swap, which a rise gate can't see. That's a level problem, and memguard's own thresholds (its TUNING-NOTE.md) are the place to deal with it. The orchestrator's free-memory check covers the level side for new workers.

Sampling while workers run is also in now.

The gate used to need a 30 s pause on the first check of each cycle, because a single reading says nothing about growth. Now `wait_or_kill` wakes once a minute while the planner and the workers run and calls `swap_sampler`, which adds a reading to the same history and drops ones older than the window. When the cycle ends, the next load wait already has readings from the last few minutes, so the pause only happens when a run was shorter than about a minute. The sampler is off with `--no-swap-check`, `--max-swap-rise 0` or `--dry-run`. The sampler itself is covered by tests; it hasn't run in a live orchestrator cycle yet.
