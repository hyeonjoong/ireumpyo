from __future__ import annotations

import argparse
import json
import sqlite3
import sys
import time
from pathlib import Path

from . import NameTagError, __version__, commits
from . import claude_code as cc
from .card import svg_card, text_card, width
from .names import LISTS, TOO_CLOSE, Name, blocked, choose, closeness, load
from .registry import Agent, Registry, this_session
from .simulate import table
from .sounds import is_hangul, romanize


def parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(prog="ireumpyo", description="Names for agent sessions that people can say, remember and tell apart.")
    ap.add_argument("--version", action="version", version=__version__)
    sub = ap.add_subparsers(dest="cmd", required=True, metavar="COMMAND")

    def cmd(name, text):
        return sub.add_parser(name, help=text, description=text)

    def lists(p):
        p.add_argument("--list", choices=LISTS, default="english", dest="words", help="where names come from (default: english)")

    p = cmd("connect", "name every Claude Code session in this folder")
    lists(p)
    p.add_argument("--user", action="store_true", help="in every folder: use your user settings instead of .claude/settings.local.json")
    p.add_argument("--no-statusline", action="store_true", help="only the hooks")
    p = cmd("disconnect", "take the hooks and the status line out again")
    p.add_argument("--user", action="store_true", help="from your user settings")
    p = cmd("who", "who is working now")
    p.add_argument("--all", action="store_true", help="also those who are done")
    p.add_argument("--json", action="store_true")
    p = cmd("call", "find an agent by name, also a misspelled one, and show the name card")
    p.add_argument("name")
    p.add_argument("--svg", type=Path, metavar="FILE", help="write the card as a picture")
    p = cmd("doing", "say what an agent is working on")
    p.add_argument("text")
    p.add_argument("--name", help="which agent (default: the session this runs in)")
    p = cmd("name", "suggest names without putting anybody on the roll")
    lists(p)
    p.add_argument("--role", default="", help='what the agent does, such as "code review"')
    p.add_argument("-n", type=int, default=1, help="how many, all different from each other")
    p.add_argument("--not-like", nargs="*", default=[], metavar="NAME", help="names in use elsewhere")
    p.add_argument("--key", default="", help="the same key gives the same names")
    p = cmd("compare", "how easily two names are mixed up")
    p.add_argument("a")
    p.add_argument("b")
    p = cmd("trailer", "add a line with the agent's name to commit messages in this repository (off until you turn it on)")
    p.add_argument("action", choices=("on", "off", "add"), help="add is what the git hook calls")
    p.add_argument("rest", nargs="*", help=argparse.SUPPRESS)
    p = cmd("log", "which agent made which commit")
    p.add_argument("name", nargs="?", default="")
    p.add_argument("-n", type=int, default=200, help="look at this many commits (default: 200)")
    p = cmd("simulate", "compare with random picks from the same list")
    lists(p)
    p.add_argument("--agents", type=int, nargs="+", default=[4, 8, 12], metavar="N")
    p.add_argument("--rounds", type=int, default=300)
    lists(cmd("hook", "answer a Claude Code hook (used by the settings)"))
    cmd("statusline", "print the status line (used by the settings)")
    lists(cmd("serve", "offer the roll to agents over MCP"))
    return ap


def main(argv=None) -> int:
    a = parser().parse_args(argv)
    if a.cmd == "hook":
        return cc.hook(a.words)
    if a.cmd == "statusline":
        return cc.statusline()
    for s in (sys.stdout, sys.stderr):
        if hasattr(s, "reconfigure"):
            s.reconfigure(errors="replace")
    try:
        return run(a)
    except (NameTagError, OSError) as e:
        print(f"Error: {e}", file=sys.stderr)
        return 1
    except sqlite3.Error as e:  # locked for long, or read-only, as in a sandbox
        print(f"Error: Cannot use the name list {Registry().file}: {e}", file=sys.stderr)
        return 1


def ago(seconds: float) -> str:
    m = max(0, int(seconds // 60))
    return "now" if m < 1 else f"{m} min" if m < 60 else f"{m // 60} h" if m < 48 * 60 else f"{m // 1440} days"


def facts(a: Agent, now: float) -> list[tuple[str, str]]:
    return [("role", a.role), ("project", a.project_name), ("session", a.short), ("model", a.model), ("doing", a.doing or a.title),
            ("state", f"working, seen {ago(now - a.seen)}" + (" ago" if now - a.seen >= 60 else "") if a.working(now) else "not working")]  # fmt: skip


def run(a) -> int:
    reg = Registry()
    if a.cmd in ("connect", "disconnect"):
        file = cc.user_settings() if a.user else Path(".claude") / "settings.local.json"
        if a.cmd == "disconnect":
            if cc.disconnect(file):
                print(f"Removed the hooks from {file}. The roll stays in {reg.file}. Commit lines are separate: ireumpyo trailer off.")
            else:
                print(f"There is nothing of ireumpyo in {file}.")
            return 0
        other = None if a.no_statusline else cc.other_status_line(file, Path())
        new = cc.connect(file, a.words, line=not a.no_statusline and other is None)
        print(f"Added the hooks to {file}. New sessions get a name." if new else f"{file} already has this.")
        if other:
            print(f"You have a status line of your own in {other}, so it was left alone. To show the name in it, pass its input on to: {cc.program()} statusline")
    elif a.cmd == "who":
        who(reg, a.all, a.json)
    elif a.cmd == "call":
        return call(reg, a.name, a.svg)
    elif a.cmd == "doing":
        if a.name:
            agent = next((x for x in reg.agents() if a.name.lower() in (x.name.lower(), x.hangul)), None)
        else:
            agent = reg.get(this_session())
        if agent is None:
            raise NameTagError(f"Nobody called {a.name} is working now." if a.name else "This shell belongs to no named session. Use --name.")
        reg.set_doing(agent, a.text)
        print(f"{agent.name}: {reg.get(agent.session).doing}")
    elif a.cmd == "name":
        used = [known(x) for x in a.not_like]
        for i in range(a.n):
            c = choose(load(a.words), used, key=f"{a.key}/{i}", role=a.role)
            used.append(c.name)
            print(c.name)
            if c.note:
                print(f"  {c.note}", file=sys.stderr)
    elif a.cmd == "compare":
        compare(a.a, a.b)
    elif a.cmd == "trailer":
        return trailer(a.action, a.rest)
    elif a.cmd == "log":
        show_log(commits.log(Path(), a.name, a.n), a.name)
    elif a.cmd == "simulate":
        if min(a.agents) < 2 or a.rounds < 1 or max(a.agents) > len(load(a.words)):
            raise NameTagError(f"--agents must be between 2 and {len(load(a.words))}, and --rounds at least 1.")
        print(table(a.words, a.agents, a.rounds))
    elif a.cmd == "serve":
        from .mcp_server import build

        build(a.words).run()
    return 0


def who(reg: Registry, everyone: bool, as_json: bool) -> None:
    rows, now = reg.agents(everyone), reg.now()
    if as_json:
        print(json.dumps([{**vars(x), "working": x.working(now)} for x in rows], ensure_ascii=False, indent=1))
        return
    if not rows:
        print("Nobody is on the roll." if everyone else "Nobody is working now. Earlier agents: ireumpyo who --all")
        return
    table_rows = [("NAME", "", "ROLE", "PROJECT", "SESSION", "SEEN", "DOING")]
    for x in rows:
        table_rows.append((x.name, x.hangul, x.role, x.project_name, x.short, ago(now - x.seen) if x.working(now) else time.strftime("%Y-%m-%d", time.localtime(x.seen)), x.doing or x.title))

    keep = [i for i in range(7) if any(r[i] for r in table_rows[1:])]
    size = {i: max(width(r[i]) for r in table_rows) for i in keep}
    for r in table_rows:
        print("  ".join(r[i] + " " * (size[i] - width(r[i])) for i in keep).rstrip())


def call(reg: Registry, text: str, svg: Path | None) -> int:
    if svg and svg.exists():
        raise NameTagError(f"{svg} exists already and was not changed. Choose another file.")
    found = reg.call(text)
    if not found:
        print(f"Nobody on the roll has a name like {text}. See: ireumpyo who --all", file=sys.stderr)
        return 1
    x, now = found[0], reg.now()
    if text.strip().lower() not in (x.name.lower(), x.hangul):
        more = ", ".join(o.name for o in found[1:4])
        print(f"Nobody is called {text}. The most similar name is {x.name}." + (f" Others: {more}." if more else "") + "\n")
    print(text_card(x.tag, facts(x, now)))
    if "/" not in x.session and not x.session.startswith("manual-"):
        print(f"\nContinue this session, in its folder: claude --resume {x.session}")
    if svg:
        svg.write_text(svg_card(x.tag, facts(x, now)), encoding="utf-8")
        print(f"Card written to {svg}")
    return 0


def known(text: str) -> Name:
    """The name from a list if it is there. Otherwise Hangul is read as Korean and anything else as an English name."""
    for words in LISTS:
        for n in load(words):
            if text.lower() in (n.text.lower(), n.hangul or None):
                return n
    if is_hangul(text):
        return Name(romanize(text).capitalize(), text)
    if not Name(text).sound:
        raise NameTagError(f"{text} cannot be compared. A name needs Latin letters or Hangul.")
    return Name(text)


def compare(a: str, b: str) -> None:
    x, y = known(a), known(b)
    v = closeness(x, y)
    print(f"{x} and {y}: likeness {v:.2f} of 1. " + ("Too close to work at the same time." if v >= TOO_CLOSE else "Far enough apart."))
    if x.text[0].lower() == y.text[0].lower():
        print("They start with the same letter, which ireumpyo avoids while it can.")
    for n in (x, y):
        if why := blocked(n.text):
            print(f"{n.text} is not used as a name: {why}.")


def trailer(action: str, rest: list[str]) -> int:
    if action == "add":
        if not rest:
            raise NameTagError("trailer add needs the commit message file. Git calls this, you do not have to.")
        commits.add_trailer(Path(rest[0]))
    elif action == "on":
        f, new = commits.turn_on(Path())
        print(f"Commits made by named agents now end with a line such as: Agent: Baram (session ab12)\nHook: {f}" if new else f"Already on in {f}")
    else:
        print("Commit messages are left alone again. Old commits keep their line." if commits.turn_off(Path()) else "It was not on here.")
    return 0


def show_log(rows: list[dict], name: str) -> None:
    named = [r for r in rows if r["agents"]]
    if not named:
        print(f"No commit by {name} in this range." if name else 'No commit here names an agent. Turn it on with "ireumpyo trailer on".')
        return
    for r in named:
        print(f"{r['commit']}  {r['date']}  {', '.join(r['agents'])}  {r['subject']}")
    count: dict[str, int] = {}
    for r in named:
        for w in r["agents"]:
            count[w] = count.get(w, 0) + 1
    print("\n" + ", ".join(f"{k}: {v}" for k, v in sorted(count.items(), key=lambda t: (-t[1], t[0]))))
    if not name:
        print(f"{len(rows) - len(named)} of {len(rows)} commits name no agent.")
