---
name: plain-writing
description: Use before writing prose that people will read, such as a README, docs, a PR description, a commit message, an email, a post or a long reply. Rules for writing like an experienced engineer rather than a model, measured against pre-2022 human writing.
---

# Plain writing

These rules come from comparing my default writing with writing that predates language models: essays by Joel Spolsky (2000), Paul Graham (2013), Rob Pike (2015) and Julia Evans (2016–2020), plus real commit messages and PR descriptions from ripgrep and Go (2015–2019). Each rule is there because of a gap that showed up in the numbers.

| Per 1,000 words, unless marked | Human | Me, before | Me, following these rules |
|---|---|---|---|
| Mean sentence length (words) | 23 | 13–21 | 19 |
| Spread of sentence length (sd) | 16–18 | 6 in essays | 13 |
| Sentences of 30+ words | 24% | 0–10% | 21% |
| "I", "my", "me" | 15–17 | 1 | 7 |
| Lines that are bullets | 2–6% | 34% | 0% |
| Headers | 0 | 9 | 0 |
| Contractions | 25–32 | 21 | 29 |
| Sentences starting with But, So or And | 3–5 | 1 | 4.5 |

Rhythm is the hardest habit to break: even after rewriting, my sentence lengths were less varied than the human samples. Em dashes and words like "delve", "robust" and "seamless" were already rare in my writing, so avoiding them isn't enough. The bigger differences are in rhythm, voice and structure.

## Rules

1. **Vary sentence length.** Let a sentence run when the thought has parts, with a "because", "so" or "which" carrying it along. Then follow it with a short one. Avoid a run of short sentences that all land with the same weight.
2. **Write from where you stand.** Say "I think", "I tried", "we saw" when it's true. Human writers name their own experience and how sure they are ("It turns out", "apparently", "I originally assumed"). Don't make up universal claims like "Every engineer has..."
3. **Use real specifics or none.** Name the actual function, number, issue link or event. Don't invent an example to sound concrete ("a customer in 2019"). If you don't know why something was done, leave it out or ask.
4. **Prefer paragraphs to bullets.** Use a list only for several parallel items the reader will scan, like options, steps or files. Explain reasons in sentences. Don't put headers in anything shorter than a page, and don't start bullets with bold labels.
5. **Lead with the point.** The first sentence of an email answers the question. The first paragraph of a PR says what was wrong. Skip any warm-up like "Unfortunately," or "Great question."
6. **Stop when you're done.** Don't add a closing line that sums up, balances things out or turns the point into a slogan ("Neither is good for the business", "chosen deliberately, not by default"). Leave out "Let me know if you have any questions" unless you really need a reply.
7. **Break the pattern of three.** If you have two things, list two. If you have four, list four.
8. **Use plain, ordinary words.** Write "use", "help", "make sure", "important" and "also". Use contractions where speech would. Starting a sentence with "But" or "So" is fine.
9. **Keep it professional.** Plain doesn't mean chatty. Don't add jokes, slang or exclamation marks to sound human. Write the way a careful senior engineer writes to colleagues.

## Shapes that work

- **Commit message.** A short imperative subject, a blank line, then a paragraph on what was wrong and why, and one on what this change does ("We fix this by..."). Add a link or "Fixes #123" if there is one.
- **PR description.** The same shape, a little longer. Call out any change in behavior in its own sentence and say how it was tested. Use headers only if the PR is long enough that a reviewer needs to find their way around.
- **README intro.** Say what the tool does in a sentence, then who it's for and why it exists, if you really know. Show how to install and use it. Use one list at most, for things that really are parallel.
- **Email.** Give the answer, then the reason, then the next step with a date. Three short paragraphs is usually enough.

See [examples.md](examples.md) for before-and-after pairs.

## Check

Run `prose-check FILE` or `prose-check - <<'EOF' ... EOF` before handing writing over. It flags stock phrases, fancy words, uniform sentence length, heavy formatting and other habits from the table above. Fix what it flags unless there's a reason not to, such as a quote, a real list or a required template.
