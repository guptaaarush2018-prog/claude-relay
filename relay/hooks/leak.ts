import type { EngineInterface, SessionRateLimit } from 'claude-code'

// The leak alarm: the 5-hour limit counts the whole account, the logs only this
// machine. When the limit is far ahead of the logs, something else is using it.

const WINDOW = 5 * 60 * 60 * 1000
const GAP = 10 // points of the limit with no local work behind them; warns again every GAP more
const LEARN_FROM = 20 // points a window needs before it can teach us what a point is worth

// Logged dollars per point of the limit. Outside usage can only make this look
// smaller, so the largest value seen is the closest to the truth. It starts from
// a full Pro window; on a bigger plan the alarm stays quiet until it has learned.
const START_RATE = 0.34

export type Gap = { used: number; local: number; gap: number; start: number }

export async function measureGap($: EngineInterface, limits: readonly SessionRateLimit[]): Promise<Gap | undefined> {
  const limit = limits.find(l => l.kind === 'five_hour')
  const resets = limit?.resetsAt ? Date.parse(limit.resetsAt) : NaN
  // A resumed session can still hold a reading from a window that has ended.
  if (!limit || !(resets > (await $.clock.now()))) return undefined

  const start = Math.round((resets - WINDOW) / 60_000) * 60_000
  const ran = await $.process.run(['python3', `${$.plugin.root}/bin/local-usage`, String(start)])
  if (ran.exitCode !== 0) return undefined
  const { dollars } = JSON.parse(ran.stdout) as { dollars: number }

  const used = limit.percentUsed
  let rate = Number((await $.store.get('leak-rate')) ?? START_RATE)
  if (used >= LEARN_FROM && used < 100 && dollars / used > rate) {
    rate = dollars / used
    await $.store.set('leak-rate', rate)
  }
  const local = Math.min(used, dollars / rate)
  return { used, local, gap: used - local, start }
}

export const describeGap = (g: Gap) =>
  `The 5-hour limit is at ${Math.round(g.used)}%, but sessions on this machine explain only about ${Math.round(g.local)}%.`

// Returns the warning when one is due. The store is shared by every session, so
// one tab warns, not all of them.
export async function checkLeak($: EngineInterface, limits: readonly SessionRateLimit[]): Promise<string | undefined> {
  const g = await measureGap($, limits)
  if (!g) return undefined
  const { value, version } = await $.store.get('leak-warned', { isVersioned: true })
  const last = value as { start: number; gap: number } | undefined
  const warnedAt = last?.start === g.start ? last.gap : 0
  if (g.gap < warnedAt + GAP) return undefined
  const { isSet } = await $.store.set('leak-warned', { start: g.start, gap: g.gap }, { ifVersion: version })
  return isSet ? describeGap(g) : undefined
}
