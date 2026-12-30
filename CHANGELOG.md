# Changelog

## 0.1.2 (2026-12-30)

- The hooks ended with an error message when their input was empty, broken or not UTF-8, and on every event when the roll could not be opened or written, for example with a read-only home folder. They now say nothing, and the session goes on without a name. The other commands still say what is wrong.

## 0.1.1 (2026-12-30)

- Word lists read again in full by a second reader. Taken out: words first heard as a person's name (Hazel, Haneul), brands and products (Galaxy, Lotus), words with a rude, sad or political second meaning in either language (Jamjari, Bueongi), and words easily misheard for another one on the same list (Elder next to Alder, Boram next to Baram). English went from 376 to 310 names, Korean from 387 to 304, and the birds, rivers and instruments lost a few. Agents that already have such a name keep it. New sessions may get other names than 0.1.0 would have given them.
- `call NAME --svg FILE` replaced an existing file without asking. It now refuses.
- `log` showed signature text such as "No signature" in front of the commit when git's `log.showSignature` is on.
- A status line drawn at the very moment a session ended could put the session back among the working ones.
- `doing` and other commands stopped with a Python traceback when the roll could not be written, for example in a sandbox. They now say so.
- `compare` refused Hangul names that are not on the list. It now reads them.

## 0.1.0 (2026-12-30)

First release: English and Korean word lists with 376 and 387 names and three themes, a choice by spelling, sound and first letter, a local roll of agent sessions, name cards in text and SVG, hooks and a status line for Claude Code, an optional line in commit messages with a log, a simulation and an MCP server.
