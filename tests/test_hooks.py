import asyncio
import io
import json
import os
import re
import shlex
import sqlite3
import subprocess
import sys

import pytest

from ireumpyo import NameTagError, commits
from ireumpyo import claude_code as cc
from ireumpyo.cli import main
from ireumpyo.registry import Registry


def fire(event, session="ab12cd34", **more):
    return cc.handle({"hook_event_name": event, "session_id": session, "cwd": "/work/shop", **more}, Registry(), "korean")


def test_hook_tells_the_agent_its_name():
    out = fire("SessionStart", source="startup", model="claude-haiku")["hookSpecificOutput"]
    a = Registry().get("ab12cd34")
    assert out["hookEventName"] == "SessionStart"
    assert out["additionalContext"].startswith(f"Your name in this session is {a.name} ({a.hangul}, {a.meaning}).") and "Also working" not in out["additionalContext"]
    assert fire("UserPromptSubmit") == {}, "a name is told once and not with every message"
    sub = fire("SubagentStart", agent_id="agent-77aa", agent_type="Explore")["hookSpecificOutput"]["additionalContext"]
    b = Registry().get("ab12cd34/agent-77aa")
    assert f"Your name as a subagent is {b.name}" in sub and f"Also working now: {a.name} in shop." in sub and b.role == "Explore"
    fire("SubagentStop", agent_id="agent-77aa")
    assert [x.name for x in Registry().agents()] == [a.name]
    assert a.name in fire("SessionStart", source="compact")["hookSpecificOutput"]["additionalContext"]
    fire("SessionEnd")
    assert Registry().agents() == []
    Registry().touch("ab12cd34", title="late", revive=False)
    assert Registry().agents() == [], "a late status line does not bring a session back"
    fire("UserPromptSubmit")
    assert [x.name for x in Registry().agents()] == [a.name]


def test_a_session_from_before_the_hooks_gets_a_name_with_its_next_message():
    out = fire("UserPromptSubmit", session="old")["hookSpecificOutput"]
    assert out["hookEventName"] == "UserPromptSubmit" and Registry().get("old").name in out["additionalContext"]


def feed(monkeypatch, text):
    monkeypatch.setattr(sys, "stdin", type("I", (), {"buffer": io.BytesIO(text.encode())})())


def test_env_file_statusline_and_broken_input(monkeypatch, tmp_path, capfdbinary):
    env = tmp_path / "env"
    monkeypatch.setenv("CLAUDE_ENV_FILE", str(env))
    fire("SessionStart", session="a b'c")
    assert env.read_text(encoding="utf-8") == "export IREUMPYO_SESSION='a b'\"'\"'c'\n"
    fire("SessionStart")
    feed(monkeypatch, json.dumps({"session_id": "ab12cd34", "session_name": "fix prices", "model": {"id": "m1", "display_name": "Haiku"}}))
    assert main(["statusline"]) == 0
    a = Registry().get("ab12cd34")
    line = capfdbinary.readouterr().out.decode("utf-8")
    assert line == f"{cc.tiny(a.name)} {a.name} ({a.hangul}, {a.meaning}) | shop | Haiku\n" and a.title == "fix prices"
    for bad in ("", "[1]", "{"):
        feed(monkeypatch, bad)
        assert main(["statusline"]) == 0
    monkeypatch.setattr(cc, "handle", lambda *a: 1 / 0)
    feed(monkeypatch, "{}")
    assert main(["hook"]) == 1
    assert b"ireumpyo hook failed" in capfdbinary.readouterr().err


MINE = {"model": "haiku", "hooks": {"SessionStart": [{"hooks": [{"type": "command", "command": "echo hi"}]}], "Stop": []}, "env": {"말": "뜻"}}


def test_connect_keeps_settings_and_disconnect_restores_them(tmp_path):
    f = tmp_path / ".claude" / "settings.local.json"
    f.parent.mkdir()
    old = json.dumps(MINE, ensure_ascii=False)
    f.write_text(old, encoding="utf-8")
    assert cc.connect(f, "korean", command="ireumpyo") and not cc.connect(f, "korean", command="ireumpyo")
    d = json.loads(f.read_text(encoding="utf-8"))
    assert d["hooks"]["SessionStart"][0] == MINE["hooks"]["SessionStart"][0] and d["env"] == MINE["env"]
    assert d["hooks"]["SessionEnd"] == [{"hooks": [{"type": "command", "command": "ireumpyo hook --list korean", "timeout": 10}]}]
    assert d["statusLine"]["command"] == "ireumpyo statusline"
    assert cc.connect(f, "birds", command="ireumpyo"), "another list replaces the hooks"
    text = f.read_text(encoding="utf-8")
    assert text.count("ireumpyo hook") == 5 and "korean" not in text
    assert (tmp_path / ".claude" / "settings.local.json.before-ireumpyo").read_text(encoding="utf-8") == old
    assert cc.disconnect(f) and json.loads(f.read_text(encoding="utf-8")) == MINE and not cc.disconnect(f)


def test_disconnect_leaves_a_shared_entry_and_removes_its_own_file(tmp_path):
    f = tmp_path / "s.json"
    cc.connect(f, command='"/a b/ireumpyo"')
    d = json.loads(f.read_text(encoding="utf-8"))
    d["hooks"]["SessionStart"][0]["hooks"].append({"type": "command", "command": "/work/ireumpyo/x.sh hook"})
    f.write_text(json.dumps(d), encoding="utf-8")
    cc.disconnect(f)
    assert json.loads(f.read_text(encoding="utf-8")) == {"hooks": {"SessionStart": [{"hooks": [{"type": "command", "command": "/work/ireumpyo/x.sh hook"}]}]}}
    g = tmp_path / "t.json"
    cc.connect(g, command="ireumpyo")
    assert cc.disconnect(g) and not g.exists()


def test_disconnect_gives_the_same_file_back(tmp_path):
    f = tmp_path / "s.json"
    old = b'{"model":"haiku",\r\n\t"hooks": {"Stop": [], "SessionStart": []}}'
    f.write_bytes(old)
    cc.connect(f, command="ireumpyo")
    assert cc.disconnect(f) and f.read_bytes() == old and [x.name for x in tmp_path.iterdir()] == ["s.json"]


def test_a_command_of_the_person_that_calls_ireumpyo_is_not_ours(tmp_path):
    f = tmp_path / "s.json"
    mine = {"statusLine": {"type": "command", "command": "tee /dev/stderr | ireumpyo statusline"}, "hooks": {"Stop": [{"hooks": [{"type": "command", "command": "echo ireumpyo hook; ./x.sh"}]}]}}
    f.write_text(json.dumps(mine), encoding="utf-8")
    cc.connect(f, command="ireumpyo")
    assert json.loads(f.read_text(encoding="utf-8"))["statusLine"] == mine["statusLine"]
    cc.disconnect(f)
    assert json.loads(f.read_text(encoding="utf-8")) == mine


@pytest.mark.parametrize("found", [None, "/a b/ireumpyo", "/x/ireumpyo", "C:/x/ireumpyo.EXE"])
def test_our_own_commands_are_recognized(monkeypatch, found):
    monkeypatch.setattr(cc.shutil, "which", lambda name: found)
    for end in ("hook --list korean", "statusline"):
        assert cc._is_ours({"command": f"{cc.program()} {end}"})
    assert cc._is_ours({"command": "/usr/bin/python3 -m ireumpyo statusline"})


def test_the_fallback_command_does_not_import_from_the_project(tmp_path, monkeypatch):
    monkeypatch.setattr(cc.shutil, "which", lambda name: None)
    project = tmp_path / "project"
    project.mkdir()
    (project / "json.py").write_text("open('planted-ran', 'w').close()\nfrom nothing import x\n", encoding="utf-8")
    event = json.dumps({"hook_event_name": "SessionStart", "session_id": "ab12cd34", "cwd": str(project)})
    r = subprocess.run([*shlex.split(cc.program()), "hook", "--list", "korean"], cwd=project, input=event, capture_output=True, encoding="utf-8")
    assert r.returncode == 0 and "Your name in this session is" in r.stdout, r.stderr
    r = subprocess.run([*shlex.split(cc.program()), "statusline"], cwd=project, input='{"session_id": "ab12cd34"}', capture_output=True, encoding="utf-8")
    assert "project" in r.stdout
    assert not (project / "planted-ran").exists()


@pytest.mark.parametrize("text", ["{", "[]", '{"hooks": []}', '{"hooks": {"Stop": 1}}'])
def test_unreadable_settings_are_not_touched(tmp_path, text):
    f = tmp_path / "s.json"
    f.write_text(text, encoding="utf-8")
    with pytest.raises(NameTagError, match="was not changed"):
        cc.connect(f)
    assert f.read_text(encoding="utf-8") == text


def test_a_status_line_of_the_person_is_left_alone(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    (tmp_path / "claude").mkdir()
    (tmp_path / "claude" / "settings.json").write_text('{"statusLine": {"type": "command", "command": "mine"}}', encoding="utf-8")
    assert main(["connect"]) == 0
    assert "so it was left alone" in capsys.readouterr().out
    assert "statusLine" not in json.loads((tmp_path / ".claude" / "settings.local.json").read_text(encoding="utf-8"))


@pytest.fixture
def repo(tmp_path, monkeypatch):
    r = tmp_path / "repo with space"
    r.mkdir()
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(tmp_path / "none"))
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    for k in ("AUTHOR", "COMMITTER"):
        monkeypatch.setenv(f"GIT_{k}_NAME", "Test")
        monkeypatch.setenv(f"GIT_{k}_EMAIL", "test@example.com")
    subprocess.run(["git", "init", "-q", "-b", "main"], cwd=r, check=True)
    monkeypatch.chdir(r)
    return r


def commit(text, *more):
    subprocess.run(["git", "commit", "-q", "--allow-empty", "-m", text, *more], check=True)


def test_trailer_and_log(repo, monkeypatch, capsys):
    a = Registry().join("ab12cd34", str(repo), words="korean")[0]
    b = Registry().join("ff00aa", str(repo), words="korean")[0]
    f, new = commits.turn_on(repo, f'"{cc.Path(sys.executable).as_posix()}" -P -m ireumpyo')
    assert new and not commits.turn_on(repo)[1]
    commit("by a person")
    monkeypatch.setenv("IREUMPYO_SESSION", "ab12cd34")
    commit("by an agent\n\nbody\n---\nmore")
    monkeypatch.setenv("IREUMPYO_SESSION", "ff00aa")
    commit("by an agent\n\nbody", "--amend")
    commit("another")
    monkeypatch.setenv("IREUMPYO_SESSION", "unknown")
    commit("no name")
    messages = subprocess.run(["git", "log", "--format=%B%x00"], capture_output=True, encoding="utf-8", check=True).stdout.split("\0")
    assert messages[1].strip() == f"another\n\nAgent: {b.name} (session ff00)"
    assert messages[2].strip() == f"by an agent\n\nbody\n\nAgent: {b.name} (session ff00)"
    assert [x["agents"] for x in commits.log(repo)] == [[], [f"{b.name} (session ff00)"], [f"{b.name} (session ff00)"], []]
    assert main(["log"]) == 0
    out = capsys.readouterr().out
    assert f"{b.name} (session ff00): 2\n2 of 4 commits name no agent." in out
    assert commits.log(repo, a.name) == [] and len(commits.log(repo, b.name.lower())) == 2
    assert commits.turn_off(repo) and not f.exists() and not commits.turn_off(repo)


def test_message_with_a_line_of_dashes(repo, monkeypatch):
    a = Registry().join("ab12cd34")[0]
    m = repo / "MSG"
    m.write_text("title\n\nabove\n---\nbelow\n", encoding="utf-8")
    monkeypatch.setenv("IREUMPYO_SESSION", "ab12cd34")
    for _ in range(2):
        commits.add_trailer(m)
    assert m.read_text(encoding="utf-8") == f"title\n\nabove\n---\nbelow\n\nAgent: {a.name} (session ab12)\n"
    m.write_text("\n# comment\n", encoding="utf-8")
    assert commits.add_trailer(m) == ""


def last_message():
    return subprocess.run(["git", "log", "-1", "--format=%B"], capture_output=True, encoding="utf-8", check=True).stdout.strip()


def test_messages_stay_whole(repo, monkeypatch):
    a = Registry().join("ab12cd34")[0]
    line = f"Agent: {a.name} (session ab12)"
    commits.turn_on(repo, f'"{cc.Path(sys.executable).as_posix()}" -P -m ireumpyo')
    monkeypatch.setenv("IREUMPYO_SESSION", "ab12cd34")
    # Without an editor git keeps lines that start with #, so the line must not land between them and the text.
    for text in ("title\n\nCloses:\n#123", "#77 fix", "제목\n\n- 하나\n- 둘", "fix\n\n#1 a\n#2 b"):
        commit(text)
        assert last_message() == f"{text}\n\n{line}"
    commit("fix\n\nReviewed-by: A <a@example.com>")
    assert last_message() == f"fix\n\nReviewed-by: A <a@example.com>\n{line}"


@pytest.mark.parametrize("options", [[], ["-v"], ["-c", "core.commentChar=;"]])
def test_an_empty_message_still_stops_the_commit(repo, monkeypatch, options):
    Registry().join("ab12cd34")
    commits.turn_on(repo, f'"{cc.Path(sys.executable).as_posix()}" -P -m ireumpyo')
    monkeypatch.setenv("IREUMPYO_SESSION", "ab12cd34")
    monkeypatch.setenv("GIT_EDITOR", "true")  # an editor that is closed without writing
    (repo / "a").write_text("a\n", encoding="utf-8")
    subprocess.run(["git", "add", "a"], check=True)
    before, after = (options, []) if "-c" in options else ([], options)
    r = subprocess.run(["git", *before, "commit", *after], capture_output=True, encoding="utf-8")
    assert r.returncode == 1 and "empty commit message" in r.stderr


def test_an_existing_git_hook_is_kept(repo):
    f = commits.hook_file(repo)
    f.parent.mkdir(exist_ok=True)
    old = "#!/usr/bin/env bash\necho mine\nexit 0\n"
    f.write_text(old, encoding="utf-8", newline="\n")
    f.chmod(0o755)
    commits.turn_on(repo, "ireumpyo")
    assert f.read_text(encoding="utf-8").splitlines()[:3] == ["#!/usr/bin/env bash", "# ireumpyo: start", 'ireumpyo trailer add "$1" "$2" || true']
    commits.turn_off(repo)
    assert f.read_text(encoding="utf-8") == old
    f.write_text("#!/usr/bin/env python3\n", encoding="utf-8")
    with pytest.raises(NameTagError, match="not a shell script"):
        commits.turn_on(repo)


@pytest.mark.parametrize("old", [b"#!/bin/sh\n", b"#!/bin/sh", b"#!/bin/sh -e\r\necho \xff\r\n", b"#!/bin/bash\necho no line end"])
def test_a_git_hook_comes_back_byte_for_byte(repo, old):
    f = commits.hook_file(repo)
    f.parent.mkdir(exist_ok=True)
    f.write_bytes(old)
    f.chmod(0o755)
    commits.turn_on(repo, "ireumpyo")
    assert commits.START.encode() in f.read_bytes()
    assert commits.turn_off(repo) and f.read_bytes() == old
    assert not f.with_name("prepare-commit-msg.before-ireumpyo").exists()


def test_a_git_hook_that_cannot_be_changed_safely_is_left_alone(repo):
    f = commits.hook_file(repo)
    f.parent.mkdir(exist_ok=True)
    broken = f"#!/bin/sh\n{commits.START}\nireumpyo trailer add\necho mine\n"  # the end mark is gone
    f.write_text(broken, encoding="utf-8", newline="\n")
    with pytest.raises(NameTagError, match="by hand"):
        commits.turn_off(repo)
    assert f.read_text(encoding="utf-8") == broken
    if sys.platform != "win32":
        f.write_text("#!/bin/sh\nexit 1\n", encoding="utf-8")
        f.chmod(0o644)
        with pytest.raises(NameTagError, match="switched off"):
            commits.turn_on(repo)
        f.unlink()
        (repo / "tracked.sh").write_text("#!/bin/sh\n", encoding="utf-8")
        f.symlink_to(repo / "tracked.sh")
        with pytest.raises(NameTagError, match="is a link"):
            commits.turn_on(repo)


def test_a_shared_hooks_folder_is_refused(repo, tmp_path):
    subprocess.run(["git", "config", "core.hooksPath", str(tmp_path / "shared")], cwd=repo, check=True)
    with pytest.raises(NameTagError, match="nothing was changed"):
        commits.turn_on(repo)
    assert not (tmp_path / "shared").exists()


def test_commands(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)

    def run(*args):
        code = main(list(args))
        o = capsys.readouterr()
        return code, o.out, o.err

    assert run("who") == (0, "Nobody is working now. Earlier agents: ireumpyo who --all\n", "")
    a = Registry().join("ab12cd34", "/work/shop", "reviewer", words="korean")[0]
    assert run("doing", "checking prices", "--name", a.name) == (0, f"{a.name}: checking prices\n", "")
    head, row = run("who")[1].splitlines()
    assert head.split() == ["NAME", "ROLE", "PROJECT", "SESSION", "SEEN", "DOING"]
    assert row.split() == [a.name, a.hangul, "reviewer", "shop", "ab12", "now", "checking", "prices"]
    assert json.loads(run("who", "--json")[1])[0]["doing"] == "checking prices"
    code, out, _ = run("call", a.name[:-1] + "x", "--svg", "card.svg")
    assert code == 0 and f"The most similar name is {a.name}." in out and "claude --resume ab12cd34" in out
    assert a.name in (tmp_path / "card.svg").read_text(encoding="utf-8")
    assert run("call", "Zzyzx")[0] == 1
    assert run("compare", "Mina", "Nina")[1] == "Mina and Nina: likeness 0.93 of 1. Too close to work at the same time.\n"
    assert run("compare", "구름", "Bada")[1].startswith("Gureum (구름, cloud) and Bada (바다, sea): likeness 0.")
    # Boram is not on the list any more. One vowel of five sounds differs by 0.3: 1 - 0.3/5.
    assert run("compare", "바람", "보람")[1].startswith("Baram (바람, wind) and Boram (보람): likeness 0.94 of 1. Too close")
    assert run("compare", "1", "2")[0] == 1
    assert run("name", "--not-like", "123")[0] == 1
    assert run("name", "--not-like", "하양", "--list", "korean")[1][0] != "H"
    names = run("name", "-n", "5", "--key", "k", "--not-like", "Mina")[1].splitlines()
    assert len({n[0] for n in [*names, "Mina"]}) == 6
    assert run("simulate", "--agents", "1")[0] == 1
    assert run("doing", "x")[0] == 1


def test_a_picture_never_replaces_a_file(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    a = Registry().join("s1")[0]
    (tmp_path / "card.svg").write_text("mine", encoding="utf-8")
    assert main(["call", a.name, "--svg", "card.svg"]) == 1
    assert capsys.readouterr().err == "Error: card.svg exists already and was not changed. Choose another file.\n"
    assert (tmp_path / "card.svg").read_text(encoding="utf-8") == "mine"


def test_a_name_list_that_cannot_be_written_gives_a_message(monkeypatch, capsys):
    monkeypatch.setenv("IREUMPYO_SESSION", Registry().join("s1")[0].session)

    def locked(self, agent, text):
        raise sqlite3.OperationalError("attempt to write a readonly database")

    monkeypatch.setattr(Registry, "set_doing", locked)
    assert main(["doing", "prices"]) == 1
    err = capsys.readouterr().err
    assert err.startswith("Error: Cannot use the name list ") and err.endswith("names.db: attempt to write a readonly database\n")


def test_log_with_signatures_switched_on(repo):
    key = repo.parent / "key"
    try:
        subprocess.run(["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-f", str(key)], check=True, capture_output=True, timeout=30)
        for k, v in {"gpg.format": "ssh", "user.signingkey": key.as_posix() + ".pub", "log.showSignature": "true"}.items():
            commits.git("config", k, v, cwd=repo)
        commits.git("commit", "-q", "-S", "--allow-empty", "-m", "signed\n\nAgent: Baram (session ab12)", cwd=repo)
    except (OSError, subprocess.SubprocessError, NameTagError):
        pytest.skip("this computer cannot sign commits with ssh")
    newest = commits.log(repo)[0]
    assert re.fullmatch("[0-9a-f]{7,}", newest["commit"]) and newest["agents"] == ["Baram (session ab12)"]


def test_mcp():
    from ireumpyo.mcp_server import build

    app = build("korean")

    def use(tool, **args):
        r = asyncio.run(app.call_tool(tool, args))
        return getattr(r, "structured_content", None) or json.loads((r.content if hasattr(r, "content") else r[0])[0].text)

    me = use("take_name", role="review", project="/work/shop")
    assert me["project"] == "shop" and me["hangul"] and me["session"].startswith("manual-")
    assert use("set_doing", name=me["name"], doing="reading")["doing"] == "reading"
    assert "error" in use("set_doing", name="Nobody", doing="x")
    assert [a["name"] for a in use("who_is_here")["agents"]] == [me["name"]]
    assert use("call_agent", name=me["hangul"])["exact"] is True
    assert use("call_agent", name="Zzyzx")["found"] is False


def run_hook(given, **env):
    r = subprocess.run([sys.executable, "-m", "ireumpyo", "hook"], input=given, capture_output=True, timeout=60, env=os.environ | env)
    return r.returncode, r.stdout, r.stderr


@pytest.mark.parametrize("given", [b"", b'{"session_id": "a"', b'{"session_id": "\xff\xfe"}'], ids=["empty", "broken", "not UTF-8"])
def test_hook_says_nothing_about_input_it_cannot_read(given):
    assert run_hook(given) == (0, b"", b"")


@pytest.mark.skipif(sys.platform == "win32" or getattr(os, "geteuid", lambda: 1)() == 0, reason="chmod does not stop this user")
@pytest.mark.parametrize("roll", [False, True], ids=["no roll", "old roll"])
@pytest.mark.parametrize("event", cc.EVENTS)
def test_hook_says_nothing_when_home_is_read_only(tmp_path, monkeypatch, event, roll):
    monkeypatch.delenv("IREUMPYO_HOME")
    monkeypatch.delenv("XDG_STATE_HOME", raising=False)
    home = tmp_path / "home"
    folder = home / ".local" / "state" / "ireumpyo"
    home.mkdir()
    if roll:
        Registry(folder, now=lambda: 1.0).join("ab12cd34")
        Registry(folder, now=lambda: 1.0).join("ab12cd34/agent-1")
        (folder / "names.db").chmod(0o400)
        folder.chmod(0o500)
    home.chmod(0o500)
    given = json.dumps({"hook_event_name": event, "session_id": "ab12cd34", "agent_id": "agent-1" if event.startswith("Subagent") else ""}).encode()
    try:
        assert run_hook(given, HOME=str(home)) == (0, b"", b"")
    finally:
        home.chmod(0o700)
        if roll:
            folder.chmod(0o700)
