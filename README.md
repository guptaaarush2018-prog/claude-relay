# relay

Claude Code re-reads the whole conversation on every step. That's fine for the first twenty minutes, but by the afternoon each small edit is dragging 200k tokens of old context behind it.

I kept running into my usage limit because of this, so I wrote relay. It's a Claude Code plugin that does two things:

**It hands off before the context gets heavy.** Around 100k tokens, Claude is told to find a good stopping point and write itself a short note: the goal, what's done, which files matter and what comes next. When the turn ends, relay swaps the conversation for that note and carries on in the same tab. You don't have to press anything.

**It picks the model for you.** Haiku reads your first prompt and sends clear, low-risk work to Sonnet. Everything else stays on Opus, including anything it isn't sure about. If a Sonnet session turns out harder than it looked, it moves itself up.

## Setup

You need Claude Code with support for plugin hook modules. I built and tested this on 2.1.133, mostly in the VS Code extension on a Mac.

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
| `/relay` | Shows the current route and context size |
| `/relay sonnet` or `/relay opus` | Sets the model for this session |
| `/relay auto` | Decides again on your next prompt |
| `/relay off` | Turns routing and reminders off for this session |

## What it could save

Mostly it depends on how long your sessions run. Here's the arithmetic for a session that starts at 30k tokens and grows by 2k per step, with a handoff at 110k:

| Steps | Context re-read without relay | With relay | Difference |
|---|---|---|---|
| 40 or fewer | same | same | none |
| 60 | 5.3M tokens | 3.7M | 30% less |
| 120 | 17.9M | 8.3M | 54% less |
| 200 | 45.8M | 13.8M | 70% less |

These are worked examples, not measurements, and they aren't the same as money off your bill. Re-read tokens are usually cached and cost less than new ones, writing the note costs a little, and the fresh context has to be cached again. If Claude Code would have compacted the session on its own, the gap is smaller too.

The swap itself doesn't cost a model call. It goes through `/compact`, but relay answers with the note Claude already wrote, so there's no separate summary to pay for. Easy sessions also save by running on Sonnet, minus one tiny Haiku call to make the choice.

## Good to know

- The new context only knows what's in the note. Every note is also saved in `~/.claude/handoffs/`, so you can go back and check one.
- Changed your mind about a handoff? Stop the turn before it ends and nothing gets swapped.
- Claude can split an easy side job into its own tab. You have to press Enter to start that one, since VS Code links can only fill in the prompt. Outside VS Code you get a prompt to paste.
- The model picker keeps saying Opus even while relay is using Sonnet. Trust `/relay`.
- The limits and routing rules are constants at the top of [`relay/hooks/register.ts`](relay/hooks/register.ts). Edit them, then run `/reload-plugins`.

To turn it off everywhere: `claude plugin disable relay@claude-tools`
