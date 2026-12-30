import pytest

from ireumpyo.names import TOO_CLOSE, Name, closeness
from ireumpyo.sounds import romanize, sound_likeness, sounds, spelling_likeness


# The first six are the examples in the official rules of the Revised Romanization or follow them directly.
@pytest.mark.parametrize("word, latin", [
    ("백마", "baengma"), ("신라", "silla"), ("별내", "byeollae"), ("구미", "gumi"), ("한밭", "hanbat"), ("왕십리", "wangsimni"),
    ("하늘", "haneul"), ("별빛", "byeolbit"), ("북소리", "buksori"), ("꽃망울", "kkonmangul"), ("설날", "seollal"), ("물레", "mulle"),
    ("글월", "geurwol"), ("먹물", "meongmul"), ("꽃잎", "kkonnip"), ("해돋이", "haedoji"), ("강아지", "gangaji"), ("윷놀이", "yunnori"), ("높새", "nopsae"),
    ("흙내", "heungnae"), ("볕뉘", "byeonnwi"), ("나뭇잎", "namunnip"), ("시냇물", "sinaenmul"), ("웃음", "useum"), ("물안개", "murangae"), ("무늬", "munui"),
])  # fmt: skip
def test_romanization(word, latin):
    assert romanize(word) == latin


def test_sounds_ignore_spelling_that_is_not_heard():
    assert sounds("Robin") == sounds("Robyn") == "robin"
    assert sounds("quill") == "kwil"
    assert sounds("Finch") == "finC"
    assert sounds("maple") == "mapul"
    assert Name("Noeul", "노을").sound == "noUl"  # not "oe" and "ul"


def test_likeness_by_hand():
    # Mina, Nina: one of four letters differs, 1 - 1/4. m and n are near sounds at 0.3, 1 - 0.3/4.
    assert spelling_likeness("Mina", "Nina") == 0.75
    assert sound_likeness("mina", "nina") == pytest.approx(0.925)
    # Two neighbours swapped are one change, 1 - 1/5.
    assert spelling_likeness("Coral", "Coarl") == pytest.approx(0.8)
    # One vowel more costs 0.6, 1 - 0.6/5.
    assert sound_likeness("dana", "danae") == pytest.approx(0.88)
    assert sound_likeness("abc", "") == 0
    assert sound_likeness("same", "same") == spelling_likeness("Same", "same") == 1


CLOSE = "Mina/Nina Dana/Dina Heron/Haron Robin/Robyn Cedar/Cider Marble/Maple Willow/Pillow Kestrel/Petrel Puffin/Muffin Coral/Carol Raven/Haven Lark/Lurk Flint/Flute"
APART = "Finch/Fjord Brook/Birch Otter/Osprey Heron/Velvet Maple/Tango Bison/Quill Canyon/Walnut Juniper/Lagoon"
CLOSE_KO = "바람/보람 구름/그림 마루/머루 나루/노루 이슬/윤슬 노을/너울 하늘/하늬 여우/여울"
APART_KO = "하늘/바다 나무/여울 도토리/바람 구슬/나비 메아리/도끼"


def pairs(text):
    for p in text.split():
        a, b = p.split("/")
        yield (Name(romanize(a).capitalize(), a), Name(romanize(b).capitalize(), b)) if a > "z" else (Name(a), Name(b))


@pytest.mark.parametrize("a, b", [*pairs(CLOSE), *pairs(CLOSE_KO)], ids=str)
def test_pairs_that_people_mix_up_are_too_close(a, b):
    assert closeness(a, b) >= TOO_CLOSE
    assert closeness(a, b) == closeness(b, a)


@pytest.mark.parametrize("a, b", [*pairs(APART), *pairs(APART_KO)], ids=str)
def test_different_names_are_not(a, b):
    assert closeness(a, b) < TOO_CLOSE


def test_korean_and_english_names_are_compared():
    assert closeness(Name("Nabi", "나비"), Name("Navy")) >= TOO_CLOSE
