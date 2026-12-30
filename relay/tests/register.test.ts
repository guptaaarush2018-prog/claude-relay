import { expect, test } from 'claude-code/testing'

const NOW = 1766424000000

// Stands in for the engine: context size, model replies, files written,
// processes run, toasts and prompts the plugin submits.
function engine(on: any, opts: { tokens?: number; reply?: string | Error; model?: string; env?: Record<string, string> } = {}) {
  const s = {
    tokens: opts.tokens ?? 10_000,
    rateLimits: [] as any[],
    toasts: [] as string[],
    runs: [] as string[][],
    writes: [] as { path: string; text: string }[],
    tools: [] as string[],
    commands: [] as string[],
    classified: [] as string[],
    submitted: [] as string[],
    ran: [] as { command: string; args: string }[],
    context: [] as string[],
  }
  const env: Record<string, string> = { HOME: '/home/u', ...opts.env }
  on('clock.now', () => ({ value: NOW }))
  on('env.get', (_: any, e: any) => ({ value: env[e.name] }))
  on('session.root', () => ({ value: '/work/proj' }))
  on('session.model', () => ({ value: opts.model ?? 'claude-opus-5-5' }))
  on('session.turns', () => ({ value: 0 }))
  on('session.usage', () => ({
    value: { startedAt: NOW, context: { window: 200_000, tokens: s.tokens }, rateLimits: s.rateLimits },
  }))
  on('model.complete', (_: any, e: any) => {
    s.classified.push(e.system)
    if (opts.reply instanceof Error) throw opts.reply
    return { value: { isAnswered: true, text: opts.reply ?? 'OPUS', usage: {} } }
  })
  on('tool.register', (_: any, e: any) => {
    s.tools.push(e.name)
    return { value: { tool: `mcp__relay__${e.name}` } }
  })
  on('command.register', (_: any, e: any) => {
    s.commands.push(e.name)
    return { value: { command: e.name } }
  })
  on('process.run', (_: any, e: any) => {
    s.runs.push(e.argv)
    return { value: { exitCode: 0, stdout: '{}', stderr: '' } }
  })
  on('fs.write', (_: any, e: any) => {
    s.writes.push({ path: e.path, text: e.text })
    return { value: undefined }
  })
  on('ui.toast', (_: any, e: any) => {
    s.toasts.push(e.text)
    return { value: undefined }
  })
  on('session.start', (_: any, e: any) => ({ cwd: e.cwd }))
  on('session.measure', (_: any, e: any) => ({ changed: e.changed }))
  on('session.compact', () => ({ messages: [] }))
  // The last prompt as it reached the engine, with any notes relay added.
  on('prompt.submit', (_: any, e: any) => {
    s.submitted.push(e.text)
    s.context = e.context ?? []
    return { text: e.text }
  })
  on('command.run', (_: any, e: any) => {
    s.ran.push({ command: e.command, args: e.args })
    return { text: '' }
  })
  on('tool.call', () => ({ result: { text: 'done' } }))
  on('turn.complete', () => ({ text: '' }))
  return s
}

// What the plugin added to a tool result.
const notes = (r: any) => (r?.context ?? []).join('\n')
// Submits a prompt and returns what relay added to it.
const ask = async ($: any, s: any, text: string) => {
  s.context = []
  await $.prompt.submit({ text, origin: { kind: 'user' } })
  return s.context.join('\n')
}
const route = async ($: any) => String((await $.command.run({ command: 'relay', args: '' }))?.text)
const handoff = (input: Record<string, string>) => ({
  tool: 'mcp__relay__handoff',
  kind: 'branch',
  model: 'sonnet',
  title: 'Fix the Login Page!',
  goal: 'g',
  next_steps: 'n',
  ...input,
})

test('registers its three tools and /relay at session start', async ($, on) => {
  const s = engine(on)
  await $.session.start({ cwd: '/', surface: 'terminal', isInteractive: true } as any)
  expect(s.tools).toEqual(['handoff', 'usage', 'escalate'])
  expect(s.commands).toEqual(['relay'])
})

test('a [relay:sonnet] tag routes to Sonnet without asking the classifier', async ($, on) => {
  const s = engine(on)
  const r = await ask($, s, '[relay:sonnet] rename foo')
  expect(s.classified.length).toBe(0)
  expect(r).toContain('call mcp__relay__escalate')
  expect(s.toasts[0]).toContain('using Sonnet')
  expect(await route($)).toContain('relay: sonnet.')
})

test('the first prompt is classified, and SONNET routes down', async ($, on) => {
  const s = engine(on, { reply: 'SONNET' })
  await ask($, s, 'fix the typo in README')
  expect(s.classified.length).toBe(1)
  expect(await route($)).toContain('relay: sonnet.')
})

test('a failed classifier keeps the session on Opus', async ($, on) => {
  const s = engine(on, { reply: new Error('timeout') })
  const r = await ask($, s, 'fix the typo in README')
  expect(s.classified.length).toBe(1)
  expect(r).toBe('')
  expect(await route($)).toContain('relay: opus.')
})

test('a session not on Opus skips the classifier', async ($, on) => {
  const s = engine(on, { model: 'claude-sonnet-5-5', reply: 'SONNET' })
  await ask($, s, 'fix the typo in README')
  expect(s.classified.length).toBe(0)
  expect(await route($)).toContain('relay: opus.')
})

test('on Sonnet, a hard follow-up moves up to Opus', async ($, on) => {
  const s = engine(on, { reply: 'OPUS' })
  await ask($, s, '[relay:sonnet] rename foo')
  await ask($, s, 'that broke the save files, find out why')
  expect(s.classified.length).toBe(1)
  expect(s.toasts.at(-1)).toContain('moving up to Opus')
  expect(await route($)).toContain('relay: opus.')
})

test('a prompt past 100k carries the handoff note', async ($, on) => {
  const s = engine(on, { tokens: 120_000 })
  const r = await ask($, s, '[relay:opus] go on')
  expect(r).toContain('context is at 120k')
})

test('/relay off silences routing and notes', async ($, on) => {
  const s = engine(on, { tokens: 120_000, reply: 'SONNET' })
  expect(await route($)).toContain('relay: auto')
  await $.command.run({ command: 'relay', args: 'off' } as any)
  const r = await ask($, s, 'fix the typo')
  expect(s.classified.length).toBe(0)
  expect(r).toBe('')
  expect(String((await $.command.run({ command: 'relay', args: 'bogus' } as any))?.text)).toContain('Usage:')
})

test('tool calls past 100k remind once, then again past the hard limit', async ($, on) => {
  const s = engine(on, { tokens: 50_000 })
  await ask($, s, '[relay:opus] go')
  expect(notes(await $.tool.call({ tool: 'Bash', command: 'ls' } as any))).toBe('')
  s.tokens = 110_000
  expect(notes(await $.tool.call({ tool: 'Bash', command: 'ls' } as any))).toContain('next natural stopping point')
  s.tokens = 120_000
  expect(notes(await $.tool.call({ tool: 'Bash', command: 'ls' } as any))).toBe('')
  s.tokens = 155_000
  expect(notes(await $.tool.call({ tool: 'Bash', command: 'ls' } as any))).toContain('past the 150k limit')
  s.tokens = 170_000
  expect(notes(await $.tool.call({ tool: 'Bash', command: 'ls' } as any))).toBe('')
  s.tokens = 181_000
  expect(notes(await $.tool.call({ tool: 'Bash', command: 'ls' } as any))).toContain('181k')
})

test('escalate moves Sonnet up, and is a no-op on Opus', async ($, on) => {
  const s = engine(on)
  const esc = { tool: 'mcp__relay__escalate', reason: 'hard' } as any
  expect(JSON.stringify(await $.tool.call(esc))).toContain('Already running')
  await ask($, s, '[relay:sonnet] rename foo')
  expect(JSON.stringify(await $.tool.call(esc))).toContain('runs on Opus')
  expect(await route($)).toContain('relay: opus.')
})

test('usage reports limits and saves them for relay-usage', async ($, on) => {
  const s = engine(on, { tokens: 42_000 })
  expect(JSON.stringify(await $.tool.call({ tool: 'mcp__relay__usage' } as any))).toContain('no reading yet')
  s.rateLimits = [{ kind: 'five_hour', percentUsed: 40, resetsAt: new Date(NOW + 30 * 60_000).toISOString() }]
  const out = JSON.stringify(await $.tool.call({ tool: 'mcp__relay__usage' } as any))
  expect(out).toContain('five_hour 40%, resets in 30 min')
  expect(out).toContain('Context: 42k')
  await new Promise(done => setTimeout(done, 20))
  expect(s.writes.some(w => w.path === '/home/u/.claude/relay/usage.json')).toBe(true)
})

test('handoff refuses bad input and notes that are too long', async ($, on) => {
  const s = engine(on)
  expect(JSON.stringify(await $.tool.call(handoff({ kind: 'later' }) as any))).toContain('kind must be')
  expect(JSON.stringify(await $.tool.call(handoff({ goal: '' }) as any))).toContain('are required')
  expect(JSON.stringify(await $.tool.call(handoff({ goal: 'x'.repeat(9000) }) as any))).toContain('the limit is 8000')
  expect(s.writes.length).toBe(0)
})

test('a branch handoff writes the notes and gives a prompt to paste', async ($, on) => {
  const s = engine(on)
  const out = JSON.stringify(await $.tool.call(handoff({ state: 'half done' }) as any))
  const path = `/home/u/.claude/handoffs/${NOW}-fix-the-login-page.md`
  expect(s.writes[0]?.path).toBe(path)
  expect(s.writes[0]?.text).toContain('# Fix the Login Page!\n\nProject: /work/proj')
  expect(s.writes[0]?.text).toContain('## State\nhalf done')
  expect(s.writes[0]?.text).not.toContain('## Files')
  expect(out).toContain(`[relay:sonnet] Fix the Login Page!. Read ${path}`)
  expect(out).toContain('No tab could be opened')
})

test('an auto branch starts relay-run in the background', async ($, on) => {
  const s = engine(on)
  const out = JSON.stringify(await $.tool.call(handoff({ start: 'auto', dir: '/other' }) as any))
  const run = s.runs.find(r => r[0] === 'sh')
  expect(run?.[3]).toContain('/bin/relay-run')
  expect(run?.slice(4)).toEqual(['/other', 'sonnet', `/home/u/.claude/handoffs/${NOW}-fix-the-login-page.md`, 'Fix the Login Page!'])
  expect(out).toContain('background session is running it')
})

test('under relay-run a continue handoff tells relay-run instead of compacting', async ($, on) => {
  const s = engine(on, { env: { RELAY_NEXT: '/tmp/next.txt' } })
  const out = JSON.stringify(await $.tool.call(handoff({ kind: 'continue', model: 'sonnet' }) as any))
  const path = `/home/u/.claude/handoffs/${NOW}-fix-the-login-page.md`
  expect(s.writes.map(w => w.path)).toEqual([path, '/tmp/next.txt'])
  expect(s.writes[1]?.text).toBe(`sonnet\n${path}\nFix the Login Page!\n`)
  expect(out).toContain('relay-run starts a fresh session on sonnet')
  expect(out).not.toContain('by itself')
  await $.turn.complete({ reason: 'answer', answer: 'ok', durationMs: 1, isAborted: false, turnId: 't1' } as any)
  await new Promise(done => setTimeout(done, 20))
  expect(s.ran.length).toBe(0)
  expect(s.submitted.length).toBe(0)
})

test('a continue handoff compacts to the notes when the turn ends', async ($, on) => {
  const s = engine(on)
  const out = JSON.stringify(await $.tool.call(handoff({ kind: 'continue', model: 'opus' }) as any))
  expect(out).toContain('stop now')
  expect(s.ran.length).toBe(0)
  await $.turn.complete({ reason: 'answer', answer: 'ok', durationMs: 1, isAborted: false, turnId: 't1' } as any)
  for (let i = 0; i < 50; i++) await Promise.resolve()
  await new Promise(done => setTimeout(done, 20))
  expect(s.ran[0]?.command).toBe('compact')
  expect(s.ran[0]?.args).toContain('# Fix the Login Page!')
  expect(s.submitted.at(-1)).toContain('Continue "Fix the Login Page!"')
})

const queued = (start: string, dir: string | undefined, where: string) =>
  test(`under relay-run a ${start} branch is queued for relay-run`, async ($, on) => {
    const path = `/home/u/.claude/handoffs/${NOW}-fix-the-login-page.md`
    const s = engine(on, { env: { RELAY_NEXT: '/tmp/next.txt', RELAY_BRANCHES: '/tmp/branches.txt' } })
    const out = JSON.stringify(await $.tool.call(handoff({ start, ...(dir ? { dir } : {}) }) as any))
    expect(s.writes.map(w => w.path)).toEqual([path])
    const sh = s.runs.filter(r => r[0] === 'sh')
    expect(sh.length).toBe(1)
    expect(sh[0]?.slice(3)).toEqual(['/tmp/branches.txt', `sonnet\t${where}\t${path}\tFix the Login Page!`])
    expect(out).toContain(`relay-run runs this branch on sonnet in ${where} after this session's work ends`)
    expect(out).toContain(path.replace(/\.md$/, '.log'))
    expect(out).toContain('do not wait for the branch')
    expect(out).not.toContain('No tab could be opened')
    expect(out).not.toContain('background session is running')
  })
queued('user', undefined, '/work/proj')
queued('auto', '/other', '/other')

test('an older relay-run (RELAY_NEXT only) keeps the paste answer', async ($, on) => {
  const s = engine(on, { env: { RELAY_NEXT: '/tmp/next.txt' } })
  const out = JSON.stringify(await $.tool.call(handoff({}) as any))
  expect(out).toContain('No tab could be opened')
  expect(s.runs.filter(r => r[0] === 'sh').length).toBe(0)
})

test('an older relay-run (RELAY_NEXT only) keeps the background auto branch', async ($, on) => {
  const s = engine(on, { env: { RELAY_NEXT: '/tmp/next.txt' } })
  const out = JSON.stringify(await $.tool.call(handoff({ start: 'auto' }) as any))
  expect(out).toContain('background session is running it')
  expect(s.runs.find(r => r[0] === 'sh')?.[3]).toContain('/bin/relay-run')
})
