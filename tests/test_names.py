import re
from itertools import combinations
from pathlib import Path

import pytest

from ireumpyo import NameTagError
from ireumpyo.names import LISTS, ROLES, TOO_CLOSE, Name, blocked, choose, closeness, find, load, role_names, same_start
from ireumpyo.simulate import bigrams, simulate, soundex, table


@pytest.mark.parametrize("words", LISTS)
def test_lists_keep_the_rules(words):
    names = load(words)
    assert len(names) >= (300 if words in ("english", "korean") else 40)
    assert len({n.text for n in names}) == len({n.sound for n in names}) == len(names), "two names look or sound the same"
    for n in names:
        assert re.fullmatch(r"[A-Z][a-z]{2,9}", n.text), n
        assert not blocked(n.text), n
        if words == "korean":
            assert re.fullmatch("[가-힣]{2,3}", n.hangul) and n.meaning, n


@pytest.mark.parametrize("words", LISTS)
def test_no_two_names_in_a_list_are_easily_misheard(words):
    # Alder and Elder 0.94, Baram and Boram 0.94 were on the lists of 0.1.0. They never worked together, but people remember yesterday's names too.
    assert max((closeness(a, b), a.text, b.text) for a, b in combinations(load(words), 2)) < (0.9, "", "")


def test_role_names_exist():
    known = {n.text for words in LISTS for n in load(words)}
    for names in ROLES.values():
        assert set(names.split()) <= known
    for words in ("english", "korean"):
        for keys in ROLES:
            assert role_names(keys[0], load(words)), (words, keys[0])


def test_screening():
    assert blocked("Claude") == "a product name"
    assert blocked("find") == "a command or tool"
    assert blocked("Main") == "a common word in agent work"
    assert blocked("Bastardo") == "contains a bad word"
    assert blocked("Niger") == blocked("Ondal") == "a word with a second meaning"
    assert blocked("Hazel") == blocked("Haneul") == "a person's name"
    assert blocked("Galaxy") == "a product name" and blocked("Bueongi") == blocked("Jamjari") == "a word with a second meaning"
    assert blocked("Bassoon") == blocked("Baram") == ""


def test_same_key_same_name_and_never_a_close_one():
    pool = load("english")
    assert choose(pool, key="a").name == choose(pool, key="a").name
    team = []
    for i in range(12):
        team.append(choose(pool, team, key=str(i)).name)
    for i, a in enumerate(team):
        for b in team[:i]:
            assert closeness(a, b) < TOO_CLOSE and not same_start(a, b)


def test_mina_and_nina_do_not_work_together():
    pool = (Name("Nina"), Name("Dina"), Name("Otto"))
    for key in "abcdefgh":
        assert choose(pool, [Name("Mina")], key=key).name == Name("Otto")


def test_the_first_letter_gives_way_before_likeness():
    c = choose((Name("Nina"), Name("Marble")), [Name("Mina")])
    assert c.name == Name("Marble") and c.note == ""
    c = choose((Name("Nina"),), [Name("Mina")])
    assert c.name == Name("Nina") and c.nearest == Name("Mina") and c.likeness == pytest.approx(0.925) and "least similar" in c.note


def test_rest_and_running_out():
    pool = (Name("Otto"), Name("Fern"))
    assert choose(pool, resting=["otto"]).name == Name("Fern")
    assert "used again early" in choose(pool, resting=["Otto", "Fern"]).note
    with pytest.raises(NameTagError, match="All 2 names"):
        choose(pool, pool)


def test_a_clear_name_matters_more_than_rest_and_the_oldest_comes_back_first():
    pool = (Name("Nina"), Name("Otto"), Name("Fern"))
    c = choose(pool, [Name("Mina")], resting=["Fern", "Otto"])  # Nina is rested but too close to Mina
    assert c.name == Name("Fern") and "used again early" in c.note


def test_role():
    assert choose(load("english"), role="code-reviewer", key="x").name.text in ROLES[("review", "critic", "audit", "검토", "리뷰")]
    # A role name that is too close to one in use is not taken.
    in_use = role_names("review", load("birds"))
    assert choose(load("birds"), in_use, role="review").name not in in_use


def test_find():
    names = list(load("korean"))
    assert [n.text for _, n in find("바람", names)] == ["Baram"]
    assert [n.text for _, n in find("BARAM", names)] == ["Baram"]
    assert find("Mangchy", names)[0][1].text == "Mangchi"
    assert find("zzyzx", names) == [] and find("???", names) == [] and find("", names) == []


def test_soundex_and_bigrams_against_known_values():
    assert [soundex(w) for w in ("Robert", "Rupert", "Tymczak", "Pfister", "Honeyman")] == ["R163", "R163", "T522", "P236", "H555"]
    # " night " and " nacht ": n, ht and t with the end mark are shared, 3 of 6 pairs on each side.
    assert bigrams("night", "nacht") == pytest.approx(0.5)


def test_simulation_shows_the_difference():
    r = simulate("english", team=8, rounds=40)
    assert r["ireumpyo"]["close"] == r["ireumpyo"]["letter"] == 0
    assert r["random"]["close"] > 0.2 and r["random"]["letter"] > 0.6
    assert r["ireumpyo"]["bigram"] < r["random"]["bigram"]
    text = table("instruments", [4], 5)
    assert text.count("\n") > 5 and "Soundex" in text


def test_the_numbers_in_the_documents_are_the_measured_ones():
    root = Path(__file__).parents[1]
    readme, korean, runs = ((root / f).read_text(encoding="utf-8") for f in ("README.md", "README.ko.md", "examples/simulation.txt"))
    assert f"{len(load('english'))} English, {len(load('korean'))} Korean" in readme
    assert f"한국어 {len(load('korean'))}개, 영어 {len(load('english'))}개" in korean
    rows = re.findall(r"^\| (English|Korean), (\d+) \| (\w+) \| (\S+) \| (\S+) \| (\S+) \| (\S+) \|$", readme, re.M)
    assert len(rows) == 6
    parts = dict(zip(("English", "Korean"), runs.split("korean, 1000"), strict=True))
    for words, team, how, close, letter, same, pairs in rows:
        assert re.search(rf"^ +{team} +{how} +{close} +{letter} +{same} +\S+ +{pairs}$", parts[words], re.M), (words, team, how)
