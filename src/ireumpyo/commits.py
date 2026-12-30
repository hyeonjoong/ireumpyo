"""Which agent made which commit: a trailer in the commit message, and a log that reads it."""

from __future__ import annotations

import os
import re
import subprocess
from pathlib import Path

from . import NameTagError
from .claude_code import program
from .registry import Registry, this_session

START, STOP = "# ireumpyo: start", "# ireumpyo: end"
SHELLS = {"sh", "bash", "dash", "zsh"}
BACKUP = ".before-ireumpyo"


def git(*args: str, cwd: Path | str = ".", stdin: str | None = None) -> str:
    try:
        r = subprocess.run(["git", *args], cwd=cwd, input=stdin, capture_output=True, encoding="utf-8", errors="replace")
    except FileNotFoundError as e:
        raise NameTagError("git was not found.") from e
    if r.returncode:
        raise NameTagError(f"git {next(x for x in args if x[0] != '-' and '=' not in x)}: {r.stderr.strip() or 'failed'}")
    return r.stdout


def hook_file(repo: Path) -> Path:
    """The prepare-commit-msg hook of this repository. Refuses a folder outside .git, which may be committed or shared."""
    folder = Path(repo, git("rev-parse", "--git-path", "hooks", cwd=repo).strip()).resolve()
    common = Path(repo, git("rev-parse", "--git-common-dir", cwd=repo).strip()).resolve()
    if not folder.is_relative_to(common):
        raise NameTagError(f"This repository keeps its hooks in {folder}, where a change could reach other people or repositories, so nothing was changed. "
                           f'To turn it on there, add this line to its prepare-commit-msg: {program()} trailer add "$1" "$2"')  # fmt: skip
    f = folder / "prepare-commit-msg"
    if not f.resolve().is_relative_to(common):
        raise NameTagError(f"{f} is a link to {f.resolve()}, outside .git, so nothing was changed.")
    return f


def _read(f: Path) -> str:
    """The exact text: line ends and odd bytes survive until _write."""
    return f.read_bytes().decode("utf-8", "surrogateescape") if f.exists() else ""


def _write(f: Path, text: str) -> None:
    f.write_bytes(text.encode("utf-8", "surrogateescape"))


def turn_on(repo: Path, command: str | None = None) -> tuple[Path, bool]:
    f = hook_file(repo)
    old = _read(f)
    if START in old:
        return f, False
    first, _, rest = (old or "#!/bin/sh\n").partition("\n")
    if not first.startswith("#!") or not SHELLS & set(re.split(r"[/\s]+", first[2:])):
        raise NameTagError(f"{f} exists and is not a shell script, so it was not changed.")
    if old and os.name != "nt" and not os.access(f, os.X_OK):
        raise NameTagError(f"{f} exists but is switched off (not executable). Turning ours on would switch it on too, so nothing was changed.")
    # Right after the first line, because an existing hook may end with exit. A failure here never stops a commit.
    block = f'{START}\n{command or program()} trailer add "$1" "$2" || true\n{STOP}\n'
    if old:
        _write(f.with_name(f.name + BACKUP), old)
    f.parent.mkdir(parents=True, exist_ok=True)
    _write(f, f"{first}\n{block}{rest}")
    f.chmod(f.stat().st_mode | 0o111)
    return f, True


def turn_off(repo: Path) -> bool:
    f = hook_file(repo)
    text = _read(f)
    if START not in text:
        return False
    before, _, rest = text.partition(START + "\n")
    _, found, after = rest.partition(STOP + "\n")
    if not found:
        raise NameTagError(f'{f} has no line "{STOP}" any more, so it was not changed. Please take our lines out by hand.')
    new, backup = before + after, f.with_name(f.name + BACKUP)
    old = _read(backup)
    if old and new in (old, old + "\n"):  # the second: a hook of one line without a line end
        _write(f, old)
        backup.unlink()
    elif new == "#!/bin/sh\n" and not old:
        f.unlink()  # we made this file
    else:
        _write(f, new)
    return True


def add_trailer(message: Path, source: str = "", reg: Registry | None = None) -> str:
    """Called by git. Adds a line only if the commit is made from a named session."""
    session = this_session()
    a = (reg or Registry()).get(session) if session else None
    if a is None:
        return ""
    folder = Path(git("rev-parse", "--absolute-git-dir").strip())
    if any((folder / x).exists() for x in ("rebase-merge", "rebase-apply", "CHERRY_PICK_HEAD", "REVERT_HEAD")):
        return ""  # moving somebody else's commit does not make it ours
    text = message.read_text(encoding="utf-8", errors="replace")
    options = []
    if os.environ.get("GIT_EDITOR") == ":":  # git says so if no editor opens. Then lines with # are text, such as #12.
        options = ["-c", "core.commentChar=\x01"]
    else:  # the comments of git, and with -v the changes, are not part of the message
        text = git("stripspace", "--strip-comments", stdin=re.split(r"(?m)^.{1,9}-{24} >8 -{24}$", text)[0])
    if not text.strip():
        return ""  # git stops at an empty message, and a trailer would hide that it is empty
    trailer = f"Agent: {a.name} (session {a.short})"
    git(*options, "interpret-trailers", "--in-place", "--no-divider", "--if-exists", "addIfDifferent", "--trailer", trailer, str(message.resolve()))
    return trailer


def log(repo: Path, name: str = "", limit: int = 200) -> list[dict]:
    """Commits with their agents, newest first. Commits without the trailer have an empty list."""
    fields = "%h%x1f%ad%x1f%s%x1f%(trailers:key=Agent,valueonly,separator=%x1e)"
    out = []
    for row in git("log", "--no-show-signature", f"-n{limit}", "-z", "--date=short", f"--format={fields}", cwd=repo).split("\0"):
        if row.strip():
            commit, date, subject, agents = row.strip("\n").split("\x1f")
            who = [x.strip() for x in agents.split("\x1e") if x.strip()]
            if not name or any(w.split(" ")[0].lower() == name.lower() for w in who):
                out.append({"commit": commit, "date": date, "subject": subject, "agents": who})
    return out
