# ireumpyo

Names for AI agent sessions that people can say, remember and tell apart, and a roll of who did what.

Run several agents and they are "agent-1", a hash, or all "Claude". Names help only if they are not mixed up. In memory experiments with 30 pharmacists and 66 students, similar spelling and similar sound both made people more likely to take a new drug name for one they had seen ([Lambert et al. 2001](https://pubmed.ncbi.nlm.nih.gov/11352410/)). Random picks from a word list run into this quickly: with 8 agents and 310 English words, 44% of teams had at least one pair that is too close by our measure, and 81% had two names with the same first letter.

An ireumpyo is a name tag. This one gives every Claude Code session a name that is far from the names now in use, keeps the roll on your computer, and can write the name into commits.

[한국어 안내](https://github.com/hyeonjoong/ireumpyo/blob/main/README.ko.md) | [Design notes (Korean)](https://github.com/hyeonjoong/ireumpyo/blob/main/docs/planning.ko.md)

```text
$ ireumpyo who
NAME             ROLE           PROJECT  SESSION  SEEN  DOING
Iyagi    이야기  writer         paper    5b20     now   second draft of the methods
Mangchi  망치    code-reviewer  shop     c47d     now   reading the price rounding change
Tomni    톱니    tester         shop     90fe     now
Yeoul    여울                   shop     ab12     now

$ ireumpyo call Mangch
Nobody is called Mangch. The most similar name is Mangchi.

 .#...#.    Mangchi (망치, hammer)
 .#.#.#.    role:    code-reviewer
 #.....#    project: shop
 ( * * )    session: c47d
 ( --- )    model:   claude-haiku-4-5
 '-----'    doing:   reading the price rounding change
            state:   working, seen now

Continue this session, in its folder: claude --resume c47d01
```

## Start

```bash
pip install git+https://github.com/hyeonjoong/ireumpyo
```

In your project folder:

```bash
ireumpyo connect --list korean
```

`connect` adds hooks and a status line to `.claude/settings.local.json`, keeps your other settings and saves a copy of the old file. If you already have a status line, yours stays. `--user` does it for all folders. `ireumpyo disconnect` takes everything of ours out again and leaves the rest. If nothing else was changed, the old file comes back byte for byte. New sessions, and subagents, are told their name when they start.

Commit lines are off until you turn them on, per repository:

```bash
ireumpyo trailer on
```

```text
$ ireumpyo log
3008f53  2026-12-30  Gaenmaeul (session dc9a)  add prices

Gaenmaeul (session dc9a): 1
1 of 2 commits name no agent.
```

A commit you make yourself gets no line. An existing shell hook is kept and `ireumpyo trailer off` restores it. A hook that is switched off, is a link to a file outside `.git` or is no shell script is not touched, and `trailer on` says so.

| command | does |
|---|---|
| `who`, `who --all` | who is working now, or everybody so far |
| `call NAME --svg card.svg` | finds an agent, also when the name is misspelled, and draws the card into a new file |
| `doing "TEXT"` | says what this session is working on |
| `name --role "code review" -n 3` | suggests names for your own scripts |
| `compare Mina Nina` | how easily two names are mixed up |
| `log`, `log NAME` | which agent made which commit |
| `simulate` | a smaller run of the comparison below, on your computer |

## How a name is chosen

1. The lists hold single words, mostly concrete ones: 310 English, 304 Korean with meaning and romanization, and smaller ones for birds, rivers and instruments (`--list`). Tests keep out words that are easily misheard for another word on the same list, and a hand-made set of product names, commands, people's names, rude words and words with a political or sad second meaning.
2. Two names are compared by spelling (letters to change) and by sound (sounds to change, where m and n or b and p count as near). The worse of the two counts. Mina and Nina score 0.93 of 1. From 0.6 on, two names are too close to work at the same time.
3. No two working agents share a first letter while that is possible.
4. A role such as "code-reviewer" gets a fitting name if one is free, such as Lynx or Dotbogi (magnifying glass).
5. A session keeps its name when it is resumed or compacted. The name then rests for 14 days before somebody else gets it, unless no other clear name is left.

1000 teams for each row, compared with random picks from the same list:

| list, agents | names | too close | same letter | same Soundex | letter pairs |
|---|---|---|---|---|---|
| English, 8 | random | 44.1% | 80.8% | 1.9% | 0.31 |
| English, 8 | ireumpyo | 0.0% | 0.0% | 0.0% | 0.17 |
| Korean, 8 | random | 57.0% | 94.7% | 2.7% | 0.39 |
| Korean, 8 | ireumpyo | 0.0% | 0.0% | 0.0% | 0.25 |
| Korean, 16 | random | 96.7% | 100.0% | 12.1% | 0.51 |
| Korean, 16 | ireumpyo | 0.0% | 0.0% | 0.0% | 0.36 |

The first three columns are the share of teams with at least one such pair. "Too close" is the measure ireumpyo itself uses, so it wins there by design. Soundex follows from the first letter rule, because its code starts with the first letter. Letter pairs (mean Dice likeness of the most similar pair) is the outside measure that it does not use. `ireumpyo simulate --list korean --agents 4 8 12 16 --rounds 1000` gives these numbers again in a few minutes, and `--list english` the others. All rows are in [examples/simulation.txt](https://github.com/hyeonjoong/ireumpyo/blob/main/examples/simulation.txt).

## Other agents

`ireumpyo serve` offers the roll over MCP (`pip install "ireumpyo[mcp] @ git+https://github.com/hyeonjoong/ireumpyo"`): `who_is_here`, `call_agent`, `take_name` and `set_doing`.

## What was tested

Automatic tests cover hand-worked likeness values, romanization, settings before and after, and real git commits. With Claude Haiku in Claude Code 2.1.340: two sessions started at the same moment got different names and reported them, a subagent reported its own name, and two commits carried the right line. These are four short runs that show the hooks work. The hook takes about 0.1 seconds on a laptop.

Nobody has tested yet whether people mix these names up less. The simulation measures likeness and not mistakes.

## Limits

- The sound of English words comes from spelling rules and not from a dictionary, and the 0.6 line was set by hand with a few dozen pairs.
- A commit made by a subagent carries the name of its main session, because its shell belongs to that session.
- A session counts as working for 48 hours after it was last seen, unless it ended. One that is resumed later keeps its name, even if a similar one was given out in the meantime.
- With more agents than first letters (in our runs from about 18 Korean or 23 English names on), first letters repeat. Likeness stays under the line for as long as the list allows.
- The Korean list was picked by hand as mostly native words and was not checked by a linguist. A few words have debated origins.
- The commit line is a note and not proof. Anyone can write it.
- If your repository keeps its git hooks outside `.git`, `trailer on` changes nothing and prints the line to add.

## Similar tools

[hcom](https://github.com/aannoo/hcom) connects agents so that they can message each other, and gives them four-letter names such as luna that are kept apart by spelling. [mcp_agent_mail](https://github.com/Dicklesworthstone/mcp_agent_mail) gives adjective and noun names such as BlueMountain. If you want messaging, use those. ireumpyo only does names: for sessions started as usual, by sound as well as spelling, in Korean too, and in commits. The idea of choosing words by phonetic distance comes from the [PGPfone alphabet](https://arxiv.org/abs/cmp-lg/9608021), and rules such as no homophones from the [EFF word lists](https://www.eff.org/deeplinks/2016/07/new-wordlists-random-passphrases).

## Development

```bash
pip install -e ".[test]"
```

```bash
pytest -n auto
```

The roll is one SQLite file in `~/.local/state/ireumpyo` (`%LOCALAPPDATA%\ireumpyo` on Windows, or `IREUMPYO_HOME`). Nothing leaves your computer. The core has no dependencies. MIT license.
