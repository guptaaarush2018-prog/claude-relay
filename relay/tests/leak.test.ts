import { expect, test } from 'claude-code/testing'

const NOW = Date.parse('2026-12-21T17:38:00Z')
const RESETS = '2026-12-21T18:40:00+00:00'

// Stands in for the engine: a clock, a store, the log total and the toasts.
function engine(on: any, dollars: number) {
  const store = new Map<string, { value: unknown; version: number }>()
  const toasts: string[] = []
  const runs: string[][] = []
  on('clock.now', () => ({ value: NOW }))
  on('store.get', (_: any, e: any) => {
    const held = store.get(e.key) ?? { value: undefined, version: 0 }
    return e.isVersioned ? held : { value: held.value }
  })
  on('store.set', (_: any, e: any) => {
    const version = (store.get(e.key)?.version ?? 0) + 1
    store.set(e.key, { value: e.value, version })
    return { value: { isSet: true, version } }
  })
  on('process.run', (_: any, e: any) => {
    runs.push(e.argv)
    return { value: { exitCode: 0, stdout: JSON.stringify({ dollars, requests: 1 }), stderr: '' } }
  })
  on('ui.toast', (_: any, e: any) => {
    toasts.push(e.text)
    return { value: undefined }
  })
  on('session.measure', (_: any, e: any) => ({ changed: e.changed }))
  return { toasts, runs, store }
}

const measure = async ($: any, percentUsed: number, resetsAt = RESETS) => {
  await $.session.measure({
    context: { window: 200000 },
    rateLimits: [{ kind: 'five_hour', percentUsed, resetsAt }],
    changed: ['rateLimits'],
  })
  for (let i = 0; i < 50; i++) await Promise.resolve()
  await new Promise(done => setTimeout(done, 20))
}

test('warns once about unexplained usage, then again when it grows', async ($, on) => {
  const { toasts, runs } = engine(on, 1.13)
  await measure($, 50)
  expect(toasts.length).toBe(1)
  expect(toasts[0]).toContain('at 50%')
  expect(toasts[0]).toContain('about 3%')
  expect(runs[0]?.[2]).toBe(String(Date.parse('2026-12-21T13:40:00Z')))
  await measure($, 51)
  expect(toasts.length).toBe(1)
  await measure($, 61)
  expect(toasts.length).toBe(2)
})

test('stays quiet when local work explains the limit', async ($, on) => {
  const { toasts } = engine(on, 17)
  await measure($, 52)
  expect(toasts.length).toBe(0)
})

test('ignores a reading from a window that has ended', async ($, on) => {
  const { toasts, runs } = engine(on, 0)
  await measure($, 90, '2026-12-21T06:40:00Z')
  expect(runs.length).toBe(0)
  expect(toasts.length).toBe(0)
})

test('learns a bigger plan', async ($, on) => {
  const { toasts, store } = engine(on, 50)
  await measure($, 30)
  expect(toasts.length).toBe(0)
  expect(Math.round(Number(store.get('leak-rate')?.value) * 100)).toBe(167)
})
