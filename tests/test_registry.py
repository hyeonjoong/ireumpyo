import re
import threading
import xml.etree.ElementTree as ET

from ireumpyo import card
from ireumpyo.names import LISTS, TOO_CLOSE, Name, closeness, load
from ireumpyo.registry import Registry, one_line


class Clock:
    t = 1_000_000.0

    def __call__(self):
        return self.t


def test_a_session_keeps_its_name(tmp_path):
    clock = Clock()
    reg = Registry(tmp_path, clock)
    a, choice = reg.join("s1", "/x/shop", "reviewer", "haiku")
    assert choice is not None and a.project_name == "shop" and a.started == clock.t
    reg.end("s1")
    clock.t += 86400 * 30
    again, choice = reg.join("s1")
    assert (again.name, again.role, again.model, again.ended, choice) == (a.name, "reviewer", "haiku", None, None)
    # Another state folder gives the same session the same name again.
    assert Registry(tmp_path / "new", clock).join("s1", "/x/shop", "reviewer")[0].name == a.name


def test_names_rest_for_two_weeks(tmp_path, monkeypatch):
    monkeypatch.setattr("ireumpyo.registry.load", lambda words: (Name("Otto"), Name("Fern")))
    clock = Clock()
    reg = Registry(tmp_path, clock)
    first = reg.join("s1")[0].name
    reg.end("s1")
    clock.t += 86400
    second = reg.join("s2")[0].name
    reg.end("s2")
    assert {first, second} == {"Otto", "Fern"}
    clock.t += 86400 * 13 + 1  # the first has rested 14 days, the second 13
    a, choice = reg.join("s3")
    assert a.name == first and choice.note == ""


def test_sessions_that_start_together(tmp_path):
    out = []
    ts = [threading.Thread(target=lambda i=i: out.append(Registry(tmp_path).join(f"s{i}")[0])) for i in range(10)]
    [t.start() for t in ts]
    [t.join() for t in ts]
    assert len({a.name for a in out}) == 10
    assert all(closeness(a.tag, b.tag) < TOO_CLOSE for a in out for b in out if a.session != b.session)


def test_working_ends_with_the_session_and_after_two_days(tmp_path):
    clock = Clock()
    reg = Registry(tmp_path, clock)
    for s in ("s1", "s1/agent-ab12cd", "s10", "s_"):
        reg.join(s)
    assert reg.get("s1/agent-ab12cd").short == "s1/ab12"
    reg.end("s1")
    assert {a.session for a in reg.agents()} == {"s10", "s_"}
    clock.t += 48 * 3600
    assert reg.agents() == [] and len(reg.agents(everyone=True)) == 4


def test_a_status_line_drawn_while_the_session_ends_does_not_bring_it_back(tmp_path):
    reg = Registry(tmp_path)
    before = reg.join("s1")[0]
    reg.end("s1")
    reg.get = lambda session: before  # what the status line read just before the end
    reg.touch("s1", title="late", revive=False)
    assert reg.agents() == []


def test_control_characters_in_a_folder_name_do_not_break_the_card(tmp_path):
    a = Registry(tmp_path).join("s1", "/x/odd\x1b\nname")[0]
    assert a.project_name == "odd name"
    ET.fromstring(card.svg_card(a.tag, [("project", a.project_name)]))


def test_call_and_doing(tmp_path):
    reg = Registry(tmp_path)
    a = reg.join("s1", words="korean")[0]
    assert reg.call(a.hangul)[0].session == reg.call(a.name.upper())[0].session == "s1"
    reg.set_doing(a, "prices\n\x1b[31m" + "x" * 200)
    text = reg.get("s1").doing
    assert text.startswith("prices [31mxxx") and len(text) == 120 and "\n" not in text and "\x1b" not in text
    assert one_line(None) == ""


def test_every_name_has_its_own_face():
    names = {n.text for words in LISTS for n in load(words)}
    assert len({card.face(n) for n in names}) == len(names) > 700
    assert card.face("Haneul") == card.face("haneul")
    assert re.fullmatch(r"\(.{3}\)", card.tiny("Haneul"))


def contrast(a, b):
    def light(h):
        v = [int(h[i : i + 2], 16) / 255 for i in (1, 3, 5)]
        r, g, b = (x / 12.92 if x <= 0.04045 else ((x + 0.055) / 1.055) ** 2.4 for x in v)
        return 0.2126 * r + 0.7152 * g + 0.0722 * b

    x, y = sorted((light(a), light(b)), reverse=True)
    return (x + 0.05) / (y + 0.05)


def test_cards_are_readable_in_light_and_dark():
    assert round(contrast("#000000", "#ffffff")) == 21
    for theme in (card.LIGHT, card.DARK):
        assert contrast(theme["text"], theme["card"]) > 7 and contrast(theme["soft"], theme["card"]) > 4.5
        for h in card.HUES:
            assert contrast(h, theme["card"]) >= 3, (h, theme)
            assert contrast("#ffffff", h) >= 3, h


def test_cards_are_escaped_and_valid():
    svg = card.svg_card(Name("Haneul", "하늘", "sky"), [("role", "<script>&"), ("doing", "y" * 100), ("model", "")])
    root = ET.fromstring(svg)
    text = "".join(root.itertext())
    assert "<script>&" in text and "하늘, sky" in text and "y" * 30 + "..." in text and "y" * 31 not in text and "http" not in svg.replace("http://www.w3.org/2000/svg", "")
    assert card.cut("가" * 40) == "가" * 15 + "..." and card.cut("x" * 33) == "x" * 33  # 212 pixels are free, a Hangul letter takes 12
    plain = card.text_card(Name("Haneul", "하늘", "sky"), [("role", "reviewer")])
    assert plain.splitlines()[0].endswith("Haneul (하늘, sky)") and plain.splitlines()[1].endswith("role:    reviewer")
    for words in LISTS:
        for n in load(words):
            assert {len(r.split("   ")[0]) for r in card.text_card(n, []).splitlines()[1:]} <= {8, 9}, n
