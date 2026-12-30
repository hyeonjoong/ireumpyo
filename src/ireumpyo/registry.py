"""The roll: which agent has which name. One small SQLite file in the user's state folder."""

from __future__ import annotations

import os
import secrets
import sqlite3
import sys
import time
from contextlib import closing
from dataclasses import dataclass
from pathlib import Path

from . import NameTagError
from .names import Choice, Name, choose, closeness, find, load

WORKING_FOR = 48 * 3600  # a session that did not end and was seen in this time counts as working
REST_FOR = 14 * 86400  # a name is not given to somebody else for this long after it was last seen
COLUMNS = "session name hangul meaning project role model started seen ended doing title".split()
TABLE = """CREATE TABLE IF NOT EXISTS agents (session TEXT PRIMARY KEY, name TEXT NOT NULL, hangul TEXT NOT NULL, meaning TEXT NOT NULL,
project TEXT NOT NULL, role TEXT NOT NULL, model TEXT NOT NULL, started REAL NOT NULL, seen REAL NOT NULL, ended REAL, doing TEXT NOT NULL, title TEXT NOT NULL)"""


def state_folder() -> Path:
    if os.environ.get("IREUMPYO_HOME"):
        return Path(os.environ["IREUMPYO_HOME"])
    if sys.platform == "win32":
        return Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local") / "ireumpyo"
    return Path(os.environ.get("XDG_STATE_HOME") or Path.home() / ".local" / "state") / "ireumpyo"


def this_session() -> str:
    """The session that this shell belongs to: from our own hook, or from Claude Code itself."""
    return os.environ.get("IREUMPYO_SESSION") or os.environ.get("CLAUDE_CODE_SESSION_ID") or ""


def one_line(text: object, limit: int = 120) -> str:
    """Text from agents and sessions, without line breaks and control characters."""
    t = " ".join("".join(c if c.isprintable() else " " for c in str(text or "")).split())
    return t if len(t) <= limit else t[: limit - 3] + "..."


@dataclass(frozen=True)
class Agent:
    session: str
    name: str
    hangul: str
    meaning: str
    project: str
    role: str
    model: str
    started: float
    seen: float
    ended: float | None
    doing: str
    title: str

    @property
    def tag(self) -> Name:
        return Name(self.name, self.hangul, self.meaning)

    @property
    def project_name(self) -> str:
        return one_line(self.project.replace("\\", "/").rstrip("/").rpartition("/")[2] or self.project)

    @property
    def short(self) -> str:
        """A few characters of the session. A subagent has its own number after the slash."""
        main, _, sub = self.session.partition("/")
        return main[:4] + (f"/{sub.removeprefix('agent-')[:4]}" if sub else "")

    def working(self, now: float) -> bool:
        return self.ended is None and now - self.seen < WORKING_FOR


class Registry:
    def __init__(self, folder: Path | None = None, now=time.time):
        self.file = (folder or state_folder()) / "names.db"
        self.now = now

    def _open(self) -> sqlite3.Connection:
        try:
            self.file.parent.mkdir(parents=True, exist_ok=True)
            db = sqlite3.connect(self.file, timeout=8, isolation_level=None)
            db.execute(TABLE)
            return db
        except (sqlite3.Error, OSError) as e:
            raise NameTagError(f"Cannot use the name list {self.file}: {e}") from e

    def _read(self, db, where: str = "", args=()) -> list[Agent]:
        return [Agent(*r) for r in db.execute(f"SELECT {', '.join(COLUMNS)} FROM agents {where}", args)]

    def get(self, session: str) -> Agent | None:
        with closing(self._open()) as db:
            return next(iter(self._read(db, "WHERE session = ?", (session,))), None)

    def agents(self, everyone: bool = False) -> list[Agent]:
        """Working agents, or all of them, newest first."""
        with closing(self._open()) as db:
            rows = self._read(db, "ORDER BY seen DESC, session")
        return rows if everyone else [a for a in rows if a.working(self.now())]

    def join(self, session: str, project: str = "", role: str = "", model: str = "", words: str = "english") -> tuple[Agent, Choice | None]:
        """Put a session on the roll. A known session keeps its name, and then there is no Choice."""
        session = session or "manual-" + secrets.token_hex(6)
        role, model, now, choice = one_line(role, 60), one_line(model, 60), self.now(), None
        with closing(self._open()) as db:
            db.execute("BEGIN IMMEDIATE")  # two sessions that start together must not get the same name
            known = self._read(db, "WHERE session = ?", (session,))
            if known:
                k = known[0]
                db.execute("UPDATE agents SET seen = ?, ended = NULL, project = ?, role = ?, model = ? WHERE session = ?",
                           (now, project or k.project, role or k.role, model or k.model, session))  # fmt: skip
            else:
                rows = self._read(db)
                in_use = [a.tag for a in rows if a.working(now)]
                resting = [a.name for a in sorted(rows, key=lambda a: a.seen) if now - a.seen < REST_FOR]
                try:
                    choice = choose(load(words), in_use, resting, key=f"{project}\0{session}", role=role)
                except NameTagError:
                    db.execute("ROLLBACK")
                    raise
                n = choice.name
                db.execute(f"INSERT INTO agents VALUES ({', '.join('?' * len(COLUMNS))})",
                           (session, n.text, n.hangul, n.meaning, project, role, model, now, now, None, "", ""))  # fmt: skip
            db.execute("COMMIT")
            return self._read(db, "WHERE session = ?", (session,))[0], choice

    def touch(self, session: str, title: str = "", model: str = "", revive: bool = True) -> Agent | None:
        """Note that a session is alive. Writes at most every 30 seconds unless something changed.

        A status line can be drawn once more after the end of a session. It must not bring it back, so it sets revive to False."""
        a = self.get(session)
        if a is None or (a.ended is not None and not revive):
            return a
        title, model = one_line(title) or a.title, one_line(model, 60) or a.model
        if self.now() - a.seen > 30 or a.ended is not None or (title, model) != (a.title, a.model):
            with closing(self._open()) as db:
                db.execute("UPDATE agents SET seen = ?, ended = NULL, title = ?, model = ? WHERE session = ? AND (ended IS NULL OR ?)",
                           (self.now(), title, model, session, revive))  # fmt: skip
        return a

    def end(self, session: str) -> None:
        """The session is over, and so are its subagents."""
        with closing(self._open()) as db:
            db.execute("UPDATE agents SET ended = ?, seen = ? WHERE ended IS NULL AND (session = ? OR substr(session, 1, ?) = ?)",
                       (self.now(), self.now(), session, len(session) + 1, session + "/"))  # fmt: skip

    def call(self, text: str) -> list[Agent]:
        """The agents a person may mean. One entry if the name is exact, best guesses first if not. Working agents win."""
        rows = sorted(self.agents(everyone=True), key=lambda a: (not a.working(self.now()), -a.seen))
        latest: dict[str, Agent] = {}
        for a in rows:
            latest.setdefault(a.name, a)
        return [latest[n.text] for _, n in find(text, [a.tag for a in latest.values()])]

    def set_doing(self, agent: Agent, text: str) -> None:
        with closing(self._open()) as db:
            db.execute("UPDATE agents SET doing = ?, seen = ? WHERE session = ?", (one_line(text), self.now(), agent.session))

    def neighbour(self, agent: Agent) -> tuple[float, Agent] | None:
        """The working agent whose name is most like this one."""
        others = [a for a in self.agents() if a.session != agent.session]
        return max(((closeness(agent.tag, a.tag), a) for a in others), key=lambda t: t[0], default=None)
