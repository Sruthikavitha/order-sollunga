import unicodedata

import pytest

from parser import MENU, parse_order


@pytest.mark.parametrize(
    ("language", "dish"),
    [
        (language, dish)
        for dish in MENU
        for language in ("tamil", "hindi", "telugu")
    ],
)
def test_each_menu_item_matches_its_native_names(language, dish):
    result = parse_order(dish["names"][language])

    assert [item["dish_id"] for item in result["items"]] == [dish["id"]]
    assert result["suggestions"] == []
    assert result["unknown"] == []


@pytest.mark.parametrize(
    ("transcript", "dish_id", "quantity"),
    [
        ("ஒரு பரோட்டா", "parotta", 1),
        ("ஒன்று இட்லி", "idli", 1),
        ("ரெண்டு தோசை", "dosai", 2),
        ("இரண்டு டீ", "tea", 2),
        ("மூணு பிரியாணி", "biryani", 3),
        ("மூன்று பொங்கல்", "pongal", 3),
        ("நாலு காபி", "coffee", 4),
        ("நான்கு சிக்கன் குழம்பு", "chicken_kuzhambu", 4),
        ("அஞ்சு சாப்பாடு", "meals", 5),
        ("ஐந்து சிக்கன் 65", "chicken_65", 5),
        ("एक पराठा", "parotta", 1),
        ("दो डोसा", "dosai", 2),
        ("तीन इडली", "idli", 3),
        ("चार बिरयानी", "biryani", 4),
        ("पांच चाय", "tea", 5),
        ("पाँच चाय", "tea", 5),
        ("ఒకటి పరాటా", "parotta", 1),
        ("రెండు దోసె", "dosai", 2),
        ("మూడు ఇడ్లీ", "idli", 3),
        ("నాలుగు పొంగలి", "pongal", 4),
        ("ఐదు టీ", "tea", 5),
        ("௨ பரோட்டா", "parotta", 2),
        ("முட்டை தோசை", "egg_dosai", 1),
    ],
)
def test_native_number_words_and_dish_names(transcript, dish_id, quantity):
    result = parse_order(transcript)

    assert [(item["dish_id"], item["quantity"]) for item in result["items"]] == [
        (dish_id, quantity)
    ]
    assert result["suggestions"] == []
    assert result["unknown"] == []


@pytest.mark.parametrize(
    ("transcript", "change", "dish_id"),
    [
        ("காரம் குறைவு பரோட்டா", "less spicy", "parotta"),
        ("காரம் கம்மி இட்லி", "less spicy", "idli"),
        ("காரம் அதிகம் தோசை", "more spicy", "dosai"),
        ("வெங்காயம் வேண்டாம் பொங்கல்", "no onion", "pongal"),
        ("कम तीखा पराठा", "less spicy", "parotta"),
        ("ज़्यादा तीखा डोसा", "more spicy", "dosai"),
        ("प्याज नहीं इडली", "no onion", "idli"),
        ("ఖారం తక్కువ దోసె", "less spicy", "dosai"),
        ("కారం ఎక్కువ పొంగలి", "more spicy", "pongal"),
        ("ఉల్లిపాయ వద్దు పరాటా", "no onion", "parotta"),
        ("उल्लि వద్దు పరాటా", "no onion", "parotta"),
    ],
)
def test_native_modifiers(transcript, change, dish_id):
    result = parse_order(transcript)

    assert [
        item["dish_id"] for item in result["items"] if change in item["changes"]
    ] == [dish_id]
    assert result["intent"] == "order"


@pytest.mark.parametrize(
    ("transcript", "intent"),
    [
        ("ஆமா", "confirm"),
        ("சரி", "confirm"),
        ("हाँ", "confirm"),
        ("అవును", "confirm"),
        ("இல்ல", "reject"),
        ("வேண்டாம்", "reject"),
        ("नहीं", "reject"),
        ("కాదు", "reject"),
    ],
)
def test_native_confirmation_and_rejection_words(transcript, intent):
    assert parse_order(transcript)["intent"] == intent


def test_native_sample_and_unicode_punctuation_normalization():
    transcript = unicodedata.normalize(
        "NFD", "  ரெண்டு!!! பரோட்டா, ஒரு தோசை—காரம் குறைவு.  "
    )

    result = parse_order(transcript)

    assert [
        (item["dish_id"], item["quantity"], item["changes"])
        for item in result["items"]
    ] == [
        ("parotta", 2, ["less spicy"]),
        ("dosai", 1, ["less spicy"]),
    ]
