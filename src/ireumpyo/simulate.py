"""How often do names get mixed up? ireumpyo's choice against random picks from the same list."""

from __future__ import annotations

import random
from itertools import combinations

from .names import TOO_CLOSE, Name, choose, closeness, load


def soundex(word: str) -> str:
    """The classic code from 1918. ireumpyo does not use it to choose, but the code starts with the first letter, which it does use."""
    codes = {c: d for d, letters in {"1": "bfpv", "2": "cgjkqsxz", "3": "dt", "4": "l", "5": "mn", "6": "r"}.items() for c in letters}
    w = [c for c in word.lower() if c.isalpha()]
    out, last = w[0].upper(), codes.get(w[0], "")
    for c in w[1:]:
        code = codes.get(c, "")
        if code and code != last:
            out += code
        if c not in "hw":
            last = code
    return (out + "000")[:4]


def bigrams(a: str, b: str) -> float:
    """Dice coefficient of letter pairs, with a mark at both ends. The second outside check."""
    x, y = ([f" {w} "[i : i + 2] for i in range(len(w) + 1)] for w in (a.lower(), b.lower()))
    left, both = list(y), 0
    for g in x:
        if g in left:
            left.remove(g)
            both += 1
    return 2 * both / (len(x) + len(y))


def describe(team: list[Name]) -> dict[str, float]:
    pairs = list(combinations(team, 2))
    return {
        "close": any(closeness(a, b) >= TOO_CLOSE for a, b in pairs),
        "nearest": max(closeness(a, b) for a, b in pairs),
        "letter": any(a.text[0] == b.text[0] for a, b in pairs),
        "soundex": any(soundex(a.text) == soundex(b.text) for a, b in pairs),
        "bigram": max(bigrams(a.text, b.text) for a, b in pairs),
    }


def simulate(words: str = "english", team: int = 8, rounds: int = 500, seed: int = 1) -> dict[str, dict[str, float]]:
    """Averages over many teams. Agents join one after another, as in real use."""
    pool, rng = load(words), random.Random(seed)
    sums = {"random": dict.fromkeys(("close", "nearest", "letter", "soundex", "bigram"), 0.0), "ireumpyo": {}}
    sums["ireumpyo"] = dict(sums["random"])
    for r in range(rounds):
        chosen: list[Name] = []
        for i in range(team):
            chosen.append(choose(pool, chosen, key=f"{seed}/{r}/{i}").name)
        for how, names in (("random", rng.sample(pool, team)), ("ireumpyo", chosen)):
            for k, v in describe(names).items():
                sums[how][k] += v / rounds
    return sums


def table(words: str, teams: list[int], rounds: int) -> str:
    rows = [f"{words}, {rounds} teams per row. Share of teams with at least one such pair.", "",
            f"{'agents':>6}  {'names':<9} {'too close':>9} {'same letter':>11} {'same Soundex':>12} {'nearest pair':>12} {'letter pairs':>12}"]  # fmt: skip
    for t in teams:
        for how, v in simulate(words, t, rounds).items():
            rows.append(f"{t:>6}  {how:<9} {v['close']:>9.1%} {v['letter']:>11.1%} {v['soundex']:>12.1%} {v['nearest']:>12.2f} {v['bigram']:>12.2f}")
    rows += ["", f"too close: likeness of {TOO_CLOSE} or more by the measure that ireumpyo itself uses, so it is expected to win there.",
             "same Soundex: the code starts with the first letter, and ireumpyo avoids equal first letters, so 0 follows from that.",
             "letter pairs (Dice) is an outside measure that ireumpyo does not use.",
             "nearest pair and letter pairs: mean likeness of the most similar pair in a team, 0 to 1."]  # fmt: skip
    return "\n".join(rows)
