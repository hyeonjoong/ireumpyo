"""A name card with a small face. The face depends only on the name."""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from html import escape

from .names import Name

EYES = ("o o", "^ ^", "- -", "O O", "* *", "u u", "+ +", "@ @")
MOUTHS = ("___", " v ", "\\_/", " o ", "---", " w ")
# Mid tones: at least 3:1 against both the light and the dark card.
HUES = ("#c2571a", "#a06a00", "#5f7f12", "#1c8552", "#0f8088", "#2a78c2", "#5b6ee0", "#8a5fd0", "#b04fb0", "#cc4778", "#d0463b", "#6f7787")
LIGHT, DARK = {"card": "#ffffff", "text": "#1c2126", "soft": "#59636e"}, {"card": "#161a1f", "text": "#eef1f4", "soft": "#a3adb8"}


@dataclass(frozen=True)
class Face:
    hair: tuple[tuple[int, ...], ...]  # three rows of seven cells, the same on both sides
    ears: int
    eyes: int
    mouth: int
    color: int


def face(name: str) -> Face:
    n = int.from_bytes(hashlib.sha256(f"face:{name.lower()}".encode()).digest(), "big")

    def take(k: int) -> int:
        nonlocal n
        n, r = divmod(n, k)
        return r

    rows = []
    for _ in range(3):
        half = [take(2) for _ in range(4)]
        rows.append((*half, *half[2::-1]))
    return Face(tuple(rows), take(3), take(len(EYES)), take(len(MOUTHS)), take(len(HUES)))


def width(text: str) -> int:
    """Columns in a terminal: Hangul and other wide letters take two."""
    return sum(2 if "\u1100" <= c <= "\uffdc" else 1 for c in text)


def cut(text: str, limit: int = 33) -> str:
    """As much as fits beside the face."""
    if width(text) <= limit:
        return text
    while width(text) > limit - 3:
        text = text[:-1]
    return text + "..."


def tiny(name: str) -> str:
    """The face in five characters, for a status line."""
    f = face(name)
    e = EYES[f.eyes]
    return f"({e[0]}{MOUTHS[f.mouth][1]}{e[2]})"


def text_card(name: Name, facts: list[tuple[str, str]]) -> str:
    f = face(name.text)
    left, right = (("|", "|"), ("(", ")"), ("{", "}"))[f.ears]
    art = [" " + "".join("#" if c else "." for c in row) + " " for row in f.hair]
    art += [f"{left} {EYES[f.eyes]}  {right}".replace("  " + right, " " + right).center(9), f"{left} {MOUTHS[f.mouth]} {right}".center(9), " '-----' "]
    side = [str(name)] + [f"{k + ':':<9}{v}" for k, v in facts if v]
    rows = max(len(art), len(side))
    art += [" " * 9] * (rows - len(art))
    side += [""] * (rows - len(side))
    return "\n".join(f"{a}   {s}".rstrip() for a, s in zip(art, side, strict=True))


def svg_card(name: Name, facts: list[tuple[str, str]]) -> str:
    f = face(name.text)
    color = HUES[f.color]
    facts = [(k, cut(v)) for k, v in facts if v]
    height = max(132, 84 + 20 * len(facts))
    out = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 420 {height}" width="420" height="{height}" role="img" aria-label="{escape(str(name), quote=True)}">',
        f"<style>.c{{fill:{LIGHT['card']};stroke:{color}}}.t{{fill:{LIGHT['text']}}}.s{{fill:{LIGHT['soft']}}}text{{font-family:system-ui,sans-serif}}"
        f"@media (prefers-color-scheme:dark){{.c{{fill:{DARK['card']}}}.t{{fill:{DARK['text']}}}.s{{fill:{DARK['soft']}}}}}</style>",
        f'<rect class="c" x="1" y="1" width="418" height="{height - 2}" rx="12" stroke-width="2"/>',
        f'<g fill="{color}">',
    ]
    for y, row in enumerate(f.hair):
        out += [f'<rect x="{24 + 12 * x}" y="{18 + 12 * y}" width="12" height="12"/>' for x, on in enumerate(row) if on]
    ear = ("", '<rect x="16" y="66" width="8" height="16"/><rect x="108" y="66" width="8" height="16"/>',
           '<circle cx="22" cy="74" r="8"/><circle cx="110" cy="74" r="8"/>')[f.ears]  # fmt: skip
    out += [ear, '<rect x="24" y="54" width="84" height="60" rx="14"/></g>', '<g fill="none" stroke="#fff" stroke-width="4" stroke-linecap="round">']
    for x in (50, 82):
        out.append({
            0: f'<circle cx="{x}" cy="74" r="2"/>', 1: f'<path d="M{x - 6} 77l6-6 6 6"/>', 2: f'<path d="M{x - 6} 74h12"/>', 3: f'<circle cx="{x}" cy="74" r="6"/>',
            4: f'<path stroke-width="3" d="M{x - 5} 71l10 6M{x + 5} 71l-10 6M{x} 68v12"/>',
            5: f'<path d="M{x - 6} 72q6 8 12 0"/>', 6: f'<path d="M{x - 6} 74h12M{x} 68v12"/>', 7: f'<path d="M{x} 68v12"/>',
        }[f.eyes])  # fmt: skip
    out.append({
        0: '<path d="M54 99h24"/>', 1: '<path d="M60 95l6 6 6-6"/>', 2: '<path d="M54 94q12 12 24 0"/>', 3: '<circle cx="66" cy="98" r="5"/>',
        4: '<path d="M62 98h8"/>', 5: '<path d="M54 95q6 9 12 0q6 9 12 0"/>',
    }[f.mouth])  # fmt: skip
    out += ["</g>", f'<text class="t" x="136" y="44" font-size="26" font-weight="600">{escape(name.text)}</text>']
    sub = ", ".join(x for x in (name.hangul, name.meaning) if x)
    out.append(f'<text class="s" x="136" y="64" font-size="13">{escape(sub)}</text>')
    for i, (k, v) in enumerate(facts):
        out.append(f'<text class="s" x="136" y="{88 + 20 * i}" font-size="12">{escape(k)}</text><text class="t" x="196" y="{88 + 20 * i}" font-size="12">{escape(v)}</text>')
    return "\n".join(x for x in [*out, "</svg>"] if x) + "\n"
