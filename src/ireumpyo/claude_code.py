"""Hooks and the status line for Claude Code."""

from __future__ import annotations

import json
import os
import re
import shlex
import shutil
import sqlite3
import sys
from pathlib import Path

from . import NameTagError
from .card import tiny
from .registry import Agent, Registry, one_line

EVENTS = ("SessionStart", "UserPromptSubmit", "SubagentStart", "SubagentStop", "SessionEnd")
# The whole command must be one that we write. A command of the person that also calls ireumpyo is not ours.
OURS = re.compile(r'(?:"(?:[^"]*/)?ireumpyo(?:\.exe)?"|(?:\S*/)?ireumpyo(?:\.exe)?|(?:"[^"]*"|\S+)(?: -P)? -m ireumpyo) (?:hook(?: --list \w+)?|statusline)', re.IGNORECASE)
BACKUP = ".before-ireumpyo"


def introduce(a: Agent, others: list[Agent], note: str = "") -> str:
    where = "as a subagent" if "/" in a.session else "in this session"
    text = f"Your name {where} is {a.tag}. It is a name tag, so that people and other agents can tell you apart. Sign hand-offs and notes with it, and give it when asked who you are."
    if others:
        text += "\nAlso working now: " + "; ".join(f"{o.name}" + (f" ({o.role})" if o.role else "") + f" in {one_line(o.project_name, 40)}" for o in others[:8])
        text += f"; and {len(others) - 8} more." if len(others) > 8 else "."
        text += ' The command "ireumpyo call NAME" says who somebody is.'
    return text + (f"\nNote: {note}." if note else "")


def handle(d: dict, reg: Registry, words: str = "english") -> dict:
    """Answer one hook event."""
    event, session = d.get("hook_event_name", ""), str(d.get("session_id") or "")
    if not session:
        return {}
    sub = f"{session}/{d['agent_id']}" if d.get("agent_id") else ""
    if event == "SessionEnd":
        reg.end(session)
    elif event == "SubagentStop":
        if sub:
            reg.end(sub)
    elif event in ("SessionStart", "SubagentStart") or (event == "UserPromptSubmit" and reg.touch(session) is None):
        if event == "SubagentStart":
            if not sub:
                return {}
            session = sub
        model = d.get("model")
        model = model.get("id", "") if isinstance(model, dict) else model
        a, choice = reg.join(session, project=str(d.get("cwd") or ""), role=str(d.get("agent_type") or ""), model=str(model or ""), words=words)
        if event == "SessionStart":
            export(session)
        others = [o for o in reg.agents() if o.session != a.session]
        return {"hookSpecificOutput": {"hookEventName": event, "additionalContext": introduce(a, others, choice.note if choice else "")}}
    return {}


def export(session: str) -> None:
    """Let shell commands of this session know which session they belong to. The commit hook reads it."""
    target = os.environ.get("CLAUDE_ENV_FILE")
    if target:
        with open(target, "a", encoding="utf-8", newline="\n") as f:
            f.write(f"export IREUMPYO_SESSION={shlex.quote(session)}\n")


def _stdin() -> dict:
    d = json.loads(sys.stdin.buffer.read().decode("utf-8"))
    return d if isinstance(d, dict) else {}


def _out(text: str) -> None:
    sys.stdout.buffer.write((text + "\n").encode("utf-8"))


def hook(words: str = "english") -> int:
    try:
        d = _stdin()
    except (ValueError, RecursionError):  # empty, broken or not UTF-8: nothing that the person could act on
        return 0
    try:
        out = handle(d, Registry(), words)
    except Exception as e:  # a missing name must never stop a session. Exit code 1 shows the message and goes on.
        if isinstance(e.__cause__ if isinstance(e, NameTagError) else e, (OSError, sqlite3.Error)):
            return 0  # the roll cannot be used, as with a read-only home. "ireumpyo who" says why, not every event
        print(f"ireumpyo hook failed: {type(e).__name__}: {e}", file=sys.stderr)
        return 1
    if out:
        _out(json.dumps(out, ensure_ascii=False))
    return 0


def statusline() -> int:
    try:
        d = _stdin()
        model = d.get("model") if isinstance(d.get("model"), dict) else {}
        a = Registry().touch(str(d.get("session_id") or ""), title=str(d.get("session_name") or ""), model=str(model.get("id") or ""), revive=False)
        if a:
            _out(" | ".join(x for x in (f"{tiny(a.name)} {a.tag}", a.project_name, str(model.get("display_name") or a.model)) if x))
    except Exception as e:
        _out(f"ireumpyo: {type(e).__name__}")
    return 0


def program() -> str:
    """How to start this program from a shell. Forward slashes, because Git Bash on Windows eats the others."""
    found = shutil.which("ireumpyo")

    def quoted(p: str) -> str:
        p = Path(p).as_posix()
        return f'"{p}"' if re.search(r"[^\w./:~-]", p) else p

    # -P: without it Python would import files such as json.py from the project folder.
    return quoted(found) if found else f"{quoted(sys.executable)} -P -m ireumpyo"


def _load(file: Path) -> tuple[str, dict]:
    try:
        old = file.read_text(encoding="utf-8") if file.exists() else ""
        data = json.loads(old) if old.strip() else {}
        if not isinstance(data, dict):
            raise ValueError("it is not an object")
        hooks = data.get("hooks", {})
        if not isinstance(hooks, dict) or not all(isinstance(v, list) for v in hooks.values()):
            raise ValueError("hooks has an unexpected form")
        return old, data
    except (ValueError, OSError) as e:
        raise NameTagError(f"{file} was not changed because it cannot be read: {e}") from e


def _is_ours(h: object) -> bool:
    return isinstance(h, dict) and bool(OURS.fullmatch(str(h.get("command", "")).strip()))


def _without_ours(data: dict) -> dict:
    """The settings without our hooks and status line. Everything else stays as it was, also inside a shared entry."""
    out = dict(data)
    if "hooks" in data:
        hooks = {}
        for event, entries in data["hooks"].items():
            kept = []
            for e in entries:
                inner = e.get("hooks") if isinstance(e, dict) else None
                if isinstance(inner, list) and any(_is_ours(h) for h in inner):
                    rest = [h for h in inner if not _is_ours(h)]
                    if rest:
                        kept.append({**e, "hooks": rest})
                else:
                    kept.append(e)
            if kept or not entries:
                hooks[event] = kept
        out["hooks"] = hooks
        if not hooks and data["hooks"]:
            del out["hooks"]
    if _is_ours(out.get("statusLine")):
        del out["statusLine"]
    return out


def _tidy(data: dict) -> dict:
    """For comparing: empty hook lists mean nothing."""
    hooks = {k: v for k, v in data.get("hooks", {}).items() if v}
    return {**{k: v for k, v in data.items() if k != "hooks"}, **({"hooks": hooks} if hooks else {})}


def _write(file: Path, data: dict) -> None:
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_bytes((json.dumps(data, indent=2, ensure_ascii=False) + "\n").encode("utf-8"))  # encoded before the file is opened


def connect(file: Path, words: str = "english", line: bool = True, command: str | None = None) -> bool:
    """Add the hooks, and the status line if asked. Returns False if nothing had to change. Keeps a copy of the old file."""
    old, data = _load(file)
    clean, command = _without_ours(data), command or program()
    new = dict(clean)
    new["hooks"] = {k: list(v) for k, v in clean.get("hooks", {}).items()}
    for event in EVENTS:
        new["hooks"].setdefault(event, []).append({"hooks": [{"type": "command", "command": f"{command} hook --list {words}", "timeout": 10}]})
    if line and "statusLine" not in new:
        new["statusLine"] = {"type": "command", "command": f"{command} statusline"}
    if new == data:
        return False
    if old and clean == data:  # only a file that has nothing of ours is a true "before"
        shutil.copyfile(file, file.with_name(file.name + BACKUP))
    _write(file, new)
    return True


def disconnect(file: Path) -> bool:
    """Take our entries out again. Later changes by the person stay. Without such changes the old file comes back as it was."""
    if not file.exists():
        return False
    _, data = _load(file)
    clean = _without_ours(data)
    if clean == data:
        return False
    backup = file.with_name(file.name + BACKUP)
    if backup.exists():
        try:
            same = _tidy(_load(backup)[1]) == _tidy(clean)
        except NameTagError:
            same = False
        if same:
            shutil.copyfile(backup, file)
            backup.unlink()
        else:
            _write(file, clean)
    elif clean:
        _write(file, clean)
    else:
        file.unlink()  # we made this file
    return True


def user_settings() -> Path:
    return Path(os.environ.get("CLAUDE_CONFIG_DIR") or Path.home() / ".claude") / "settings.json"


def other_status_line(target: Path, project: Path) -> Path | None:
    """A settings file that already has a status line of the person's own. Ours would hide it."""
    for f in dict.fromkeys((target, project / ".claude" / "settings.local.json", project / ".claude" / "settings.json", user_settings())):
        try:
            line = _load(f)[1].get("statusLine")
        except NameTagError:
            continue
        if line and not _is_ours(line):
            return f
    return None
