# Before and after

Each "before" is my unedited default, written by a fresh session with no style guidance. Each "after" follows the rules in SKILL.md.

## Email

Before:

> Unfortunately we won't be able to ship by Friday. The payment integration tests started failing yesterday after the provider updated their sandbox API, and we don't want to release anything that touches checkout until those pass.
>
> We've found the cause, which is a change in how they return refund status, and Priya is working on the fix now. If that goes in tomorrow as planned, we'll need a day to rerun the full test suite and do a manual check of the payment flow.
>
> Based on that, Tuesday looks realistic. I'll confirm by Monday afternoon, or let you know sooner if anything changes.

After:

> Friday won't work, but Tuesday looks realistic.
>
> The payment integration tests started failing yesterday after the provider changed how their sandbox returns refund status, and we don't want to ship anything that touches checkout until they pass. Priya has a fix and expects to merge it tomorrow. After that we need about a day to rerun the full suite and check the payment flow by hand.
>
> I'll confirm Tuesday by Monday afternoon, or sooner if something changes.

The answer and the new date come first. "Unfortunately" and "Based on that" are gone.

## PR description

Before: a title, then headers for Summary, Changes, Tests and Notes for reviewers, with eight bullets under them.

After:

> **Replace the retry loop in HttpClient with exponential backoff**
>
> `HttpClient.request()` retried failed requests three times with a fixed 500 ms wait. That's fine for a one-off network blip. But when a downstream service slows down, every client retries at the same moment, and the retries make the outage worse.
>
> This adds a `RetryPolicy` that waits a random time between 0 and min(10 s, 200 ms × 2^attempt) for up to five attempts, and honors `Retry-After` on 429 and 503 responses when the server sends one. `HttpClient` takes it as an optional constructor argument. Existing callers get the defaults and don't need changes.
>
> One change in behavior: we no longer retry 4xx responses other than 429. I think retrying them was a bug. If anything relies on retrying a 409, tell me and I'll make it configurable.
>
> The tests use a seeded random source to check the delay bounds and the attempt limit, and a stub server to check that the client gives up after the last attempt.

This has the same facts in four paragraphs, which is how the Go and ripgrep PRs read. The change in behavior gets its own paragraph, so a reviewer still finds it. Sentences run from 7 to 38 words.

## Essay paragraph

Before:

> Every engineer has opened an old codebase and thought it would be faster to start over. The code is messy, the naming is inconsistent, and nobody remembers why half of it exists. A rewrite feels like the clean solution. It usually isn't.
>
> The main problem is that old code holds knowledge you can't see. That strange conditional in the billing module is probably there because a customer in 2019 had an edge case that broke invoicing.

After:

> I've wanted to rewrite almost every codebase I've inherited. The code is hard to follow and I can't tell why half of it is there, so starting over feels faster. It almost never is.
>
> Part of why the code is hard to follow is that it's been fixed so many times. An odd check in a billing module is usually there because someone hit a bug, and whoever fixed it didn't write down why. A rewrite throws those fixes away, and you find them again one at a time, usually after your users do.

The writer now speaks from their own experience instead of a universal claim, and the list of three is gone. The made-up "customer in 2019" is replaced with a claim the writer can actually make. Sentence lengths now run from 4 to 23 words.

## README intro

Before: two paragraphs, then "What it does:" and five bullets.

After:

> logtail watches log files on a few servers at once and tells you when the error rate jumps. It connects over SSH, so there's nothing to install on the servers and no database to look after.
>
> You give it a config file with the hosts and files to follow. It counts lines that match an error pattern, which you can change if the defaults don't fit your log format, and alerts when the count passes a fixed limit like 50 a minute or jumps well above the last 15 minutes. Alerts for one incident are grouped. So a bad deploy sends a single Slack message instead of a hundred.
>
> Run `logtail --help` for the options.

Most of the bullets were features that read better as sentences. If the real reason the tool was written is known, add it in one or two sentences after the first paragraph. Don't make one up.
