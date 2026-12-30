"""Word lists, screening and the choice of a name."""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from functools import cache, lru_cache
from importlib.resources import files

from . import NameTagError
from .sounds import hangul_sounds, is_hangul, romanize, sound_likeness, sounds, spelling_likeness

LISTS = ("english", "korean", "birds", "rivers", "instruments")
TOO_CLOSE = 0.6  # set with the hand-made pairs in tests/test_sounds.py
LOOK_AT = 12  # how many candidates compete on distance. More would pick the same few outliers again and again.

# Exact words that must never be a name. Small on purpose: the lists themselves are hand-picked.
PRODUCTS = set("""claude opus sonnet haiku fable mythos anthropic gemini gemma bard llama mistral grok codex cursor devin copilot siri alexa cortana
bixby windsurf aider cline cody jules manus qwen kimi deepseek perplexity falcon phi nova titan docker podman kafka spark hadoop oracle sora redis
postgres mongo sentry slack notion linear jira asana discord zoom teams figma canva github gitlab chrome safari firefox opera brave edge
windows ubuntu debian fedora arch vercel netlify heroku azure amazon
atlas comet cascade jasper husky eclipse iceberg ripple flax ember jasmine mercury
delta domino fossil galaxy goose gopher jaguar kayak lotus mango paddle pocket rocket sage sequoia zenith zephyr avon""".split())
COMMANDS = set("""git cat find make rake sed awk grep node ruby rust go swift python perl bash dash fish nano vim emacs yarn bun deno npm pip cargo
brew curl top kill sort cut tail head less more date time test echo env touch wait watch screen join split paste yes who call ruff black flask django
rails react vue svelte ant maven gradle nest puma unicorn celery jest mocha cypress selenium pandas julia scala java kotlin elixir bison""".split())
CONFUSING = set("""agent user admin root main master branch commit merge push pull tag null none true false error warning delete remove stop start
yes no ok all any other me you human person system assistant server client kernel engine window button border widget stream water canary""".split())
BAD = set("""ass arse bastard bitch cock crap cum damn dick fag fuck hell hoe jap jerk nazi piss poop porn pussy rape sex shit slut tit turd twat wank whore
slave cancer corpse gimp cripple moron idiot dummy booger boner bugger bollocks butt
byeongsin gaesaekki jiral jonna michin ssibal shibal nom nyeon jaji boji ttongkko ttong""".split())
# Words that are first heard as a given name. "Hazel changed this file" must not sound like a colleague.
PEOPLE = set("""amber autumn basil brook daisy ginger hazel iris ivory ivy juniper laurel lily myrtle olive poppy river robin rosemary rowan scarlet sienna violet
willow martin merlin viola clyde fraser hudson lena mackenzie murray shannon haneul iseul boram seulgi narae areum hanbyeol saetbyeol saebyeol bora
dasom garam raon gaon danbi saebom hanul hanui sarang""".split())
# Fine words that also have a rude, political or sad meaning, sound like such a word, or are the name of a well-known person or a deity.
SECOND = set("""cougar beaver cotton raccoon satin hemlock donkey weasel jackal tornado hollow organ cuckoo bulbul krishna jordan niger kama snake
columbia potomac dongmu mireu haechan ondal dwiju norigae neulbom maemi subak bakwi bakkkot
kitten lemon melon shadow yellow swallow congo dnieper marne lyre oder volga neva thyme cymbal ppalgang parang nuri hannuri bueongi sokuri hwaetbul
hobak myeolchi ssaragi ungdeongi kkamagwi byeorang meokgureum sojjeoksae halmikkot halmisae ppeokkugi neoguri yeou ssogari songsari ttaksae ipsae jebi
jamjari bandal ttukbaegi chima buchae baeung""".split())


@dataclass(frozen=True)
class Name:
    text: str  # Haneul
    hangul: str = ""
    meaning: str = ""

    @property
    def sound(self) -> str:
        if is_hangul(self.hangul):
            return hangul_sounds(self.hangul)
        return sounds(self.text, korean=bool(self.hangul))

    def __str__(self) -> str:
        extra = ", ".join(x for x in (self.hangul, self.meaning) if x)
        return f"{self.text} ({extra})" if extra else self.text


def blocked(word: str) -> str:
    """Why a word cannot be a name, or an empty string."""
    w = word.lower()
    for words, why in ((PRODUCTS, "a product name"), (COMMANDS, "a command or tool"), (CONFUSING, "a common word in agent work"), (BAD, "a bad word"),
                       (PEOPLE, "a person's name"), (SECOND, "a word with a second meaning")):
        if w in words:
            return why
    if any(b in w for b in BAD if len(b) > 4):
        return "contains a bad word"
    return ""


@cache
def load(name: str) -> tuple[Name, ...]:
    if name not in LISTS:
        raise NameTagError(f"There is no list called {name}. Lists: {', '.join(LISTS)}.")
    out = []
    for line in files("ireumpyo").joinpath("words", f"{name}.txt").read_text(encoding="utf-8").splitlines():
        word, _, meaning = line.strip().partition(" ")
        if word and word != "#":
            out.append(Name(romanize(word).capitalize(), word, meaning) if is_hangul(word) else Name(word.capitalize(), "", meaning))
    return tuple(out)


@lru_cache(maxsize=200_000)
def closeness(a: Name, b: Name) -> float:
    """0 to 1: how easily two names are mixed up, by spelling or by sound, whichever is worse."""
    return max(spelling_likeness(a.text, b.text), sound_likeness(a.sound, b.sound))


def same_start(a: Name, b: Name) -> bool:
    return a.text[0].lower() == b.text[0].lower() or a.sound[0] == b.sound[0]


# What the role mentions, and names that go with it. A name is only taken from here if it is in the chosen list and far enough from the others.
ROLES = {
    ("review", "critic", "audit", "검토", "리뷰"): "Lynx Hawthorn Kestrel Eagle Quill Osprey Heron Owl Clarinet Dotbogi Dalmuri Olppaemi Doksuri Haetsal",
    ("test", "qa", "verify", "검증", "시험", "테스트"): "Beetle Magnet Badger Pickle Thimble Quail Wren Cricket Triangle Baneul Gaemi Maetdol Tomni",
    ("doc", "write", "edit", "문서", "글"): "Quill Lantern Ribbon Papaya Lark Linnet Geulssi Geurwol Byeoru Meongmul Iyagi Jongi",
    ("research", "explore", "search", "조사", "탐색", "연구"): "Voyage Horizon Otter Beacon Tern Gireogi Giljabi",
    ("build", "code", "develop", "implement", "개발", "구현"): "Cabin Hammock Timber Granite Copper Marimba Mangchi Beteul Jaenggi Mulle",
    ("design", "front", "ui", "디자인", "화면"): "Mosaic Velvet Prism Indigo Doodle Kingfisher Munui Maedeup",
    ("data", "analy", "데이터", "분석"): "Pebble Orchard Lattice Starling Marimba Guseul Mulgyeol Jagal Joyakdol Morae",
    ("secur", "guard", "보안"): "Castle Locket Thistle Goshawk Bitjang Ultari Doldam Seomdol",
    ("plan", "lead", "manage", "기획", "조율"): "Summit Orbit Crane Carillon Maru Durumi Nadeuri Dure Byeoljari",
}  # fmt: skip


def role_names(role: str, pool: tuple[Name, ...]) -> list[Name]:
    r = role.lower()
    wanted = {w for keys, names in ROLES.items() if any(k in r for k in keys) for w in names.split()}
    return [n for n in pool if n.text in wanted]


@dataclass(frozen=True)
class Choice:
    name: Name
    nearest: Name | None  # the name in use that is most like it
    likeness: float
    note: str = ""


def choose(pool, in_use=(), resting=(), key: str = "", role: str = "") -> Choice:
    """Pick a name far from those in use. The same key, pool and situation always give the same name.

    in_use: names working now. resting: spellings that were used recently and should wait, oldest first."""
    in_use, age = list(in_use), {r.lower(): i for i, r in enumerate(resting)}
    taken = {n.text.lower() for n in in_use}
    free = [n for n in pool if n.text.lower() not in taken]
    if not free:
        raise NameTagError(f"All {len(taken)} names in this list are in use. Choose another list with --list.")
    rested = [n for n in free if n.text.lower() not in age]
    recent = sorted((n for n in free if n.text.lower() in age), key=lambda n: age[n.text.lower()])
    early = "no rested name is clearly different, so a recent one is used again early"

    def order(n: Name) -> bytes:
        return hashlib.sha256(f"{key}\0{n.text}".encode()).digest()

    def worst(n: Name) -> tuple[float, Name | None]:
        return max(((closeness(n, u), u) for u in in_use), key=lambda t: t[0], default=(0.0, None))

    def best(names, strict_start: bool, note: str = "") -> Choice | None:
        good = []
        for n in sorted(names, key=order):
            if strict_start and any(same_start(n, u) for u in in_use):
                continue
            score, who = worst(n)
            if score < TOO_CLOSE:
                good.append((score, order(n), n, who))
                if len(good) == LOOK_AT:
                    break
        if not good:
            return None
        score, _, n, who = min(good, key=lambda t: t[:2])
        return Choice(n, who, score, note)

    fits = role_names(role, tuple(rested)) if role else []
    if found := best(fits, True) or best(rested, True) or best(rested, False):
        return found
    # A clear name matters more than a long rest. The half that rested longest goes first.
    for names in (recent[: (len(recent) + 1) // 2], recent):
        if found := best(names, True, early) or best(names, False, early):
            return found
    score, who, n = min(((*worst(n), n) for n in sorted(free, key=order)), key=lambda t: t[0])
    return Choice(n, who, score, "no free name is clearly different from those in use, so this is the least similar one")


def find(text: str, names: list[Name]) -> list[tuple[float, Name]]:
    """Names that a person may have meant, best first. An exact match is returned alone."""
    t = text.strip()
    exact = [n for n in names if t.lower() == n.text.lower() or (t and t == n.hangul)]
    if exact:
        return [(1.0, exact[0])]
    if is_hangul(t):
        ways = [Name(romanize(t).capitalize(), t)]
    else:
        ways = [Name(t), Name(t, "?")]  # heard as English or as romanized Korean
    if not ways[0].sound:
        return []
    scored = [(max(closeness(w, n) for w in ways), n) for n in names]
    return sorted((s for s in scored if s[0] >= TOO_CLOSE), key=lambda s: (-s[0], s[1].text))
