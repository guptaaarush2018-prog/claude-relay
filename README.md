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

About 60% of my own usage was Claude re-reading old context. When I took about five weeks of my session logs and simulated a handoff at 100k tokens, total usage came out roughly **19 to 30% lower**.

That's a simulation on one person's logs, so treat it as a rough guide. Long sessions gain the most, and sessions that never reach 100k gain nothing from handoffs. The model routing comes on top of that and isn't in the number: easy sessions run on Sonnet, minus one tiny Haiku call to make the choice.

You might think an earlier handoff would save more. I tried 50k, and it cost more, because every fresh start has to load the system prompt, tools and project notes again.

The swap itself doesn't cost a model call. It goes through `/compact`, but relay answers with the note Claude already wrote, so there's no separate summary to pay for.

## Good to know

- The new context only knows what's in the note. Every note is also saved in `~/.claude/handoffs/`, so you can go back and check one.
- Changed your mind about a handoff? Stop the turn before it ends and nothing gets swapped.
- Claude can split an easy side job into its own tab. You have to press Enter to start that one, since VS Code links can only fill in the prompt. Outside VS Code you get a prompt to paste.
- The model picker keeps saying Opus even while relay is using Sonnet. Trust `/relay`.
- The limits and routing rules are constants at the top of [`relay/hooks/register.ts`](relay/hooks/register.ts). Edit them, then run `/reload-plugins`.

To turn it off everywhere: `claude plugin disable relay@claude-tools`
