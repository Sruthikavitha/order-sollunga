import pytest

from parser import parse_order


@pytest.mark.parametrize(
    ("transcript", "expected"),
    [
        ("oru parotta", [("parotta", 1)]),
        ("2 parotta", [("parotta", 2)]),
        ("rendu parotta", [("parotta", 2)]),
        ("ondru porota", [("parotta", 1)]),
        ("moonu dosai", [("dosai", 3)]),
        ("naalu idli", [("idli", 4)]),
        ("anju tea", [("tea", 5)]),
        ("oru chicken kuzhambu", [("chicken_kuzhambu", 1)]),
        ("oru kuzhambu", [("chicken_kuzhambu", 1)]),
        ("oru thosai", [("dosai", 1)]),
        ("ven pongal", [("pongal", 1)]),
        ("saapadu", [("meals", 1)]),
        ("biriyani", [("biryani", 1)]),
        ("kozhi kuzhambu", [("chicken_kuzhambu", 1)]),
        ("mutta dosai", [("egg_dosai", 1)]),
        ("kaapi", [("coffee", 1)]),
        ("filter coffee", [("coffee", 1)]),
        ("chicken 65", [("chicken_65", 1)]),
        ("ek paratha", [("parotta", 1)]),
        ("do idli", [("idli", 2)]),
        ("teen dosa", [("dosai", 3)]),
        ("char chai", [("tea", 4)]),
        ("ek coffee", [("coffee", 1)]),
        ("do chicken curry", [("chicken_kuzhambu", 2)]),
        ("parotta rendu dosai", [("parotta", 1), ("dosai", 2)]),
        ("ek anda dosa", [("egg_dosai", 1)]),
        ("teen biryani", [("biryani", 3)]),
        ("ek thali", [("meals", 1)]),
        ("char pongal", [("pongal", 4)]),
        ("okati parota", [("parotta", 1)]),
        ("rendu idli", [("idli", 2)]),
        ("moodu dosa", [("dosai", 3)]),
        ("naalugu coffee", [("coffee", 4)]),
        ("okati chicken curry", [("chicken_kuzhambu", 1)]),
        ("rendu biryani", [("biryani", 2)]),
        ("okati guddu dosa", [("egg_dosai", 1)]),
        ("moodu pongal", [("pongal", 3)]),
        ("okati bhojan", [("meals", 1)]),
        ("rendu టీ", [("tea", 2)]),
        ("oru egg dosa and do chai", [("egg_dosai", 1), ("tea", 2)]),
        ("oru பரோட்டா", [("parotta", 1)]),
        ("ek डोसा", [("dosai", 1)]),
        ("okati దోసె", [("dosai", 1)]),
    ],
)
def test_spoken_order_phrases(transcript, expected):
    result = parse_order(transcript)

    assert [
        (item["dish_id"], item["quantity"]) for item in result["items"]
    ] == expected
    assert result["suggestions"] == []
    assert result["unknown"] == []
    assert result["intent"] == "order"


def test_example_order_and_order_wide_modifier():
    result = parse_order(
        "rendu parotta oru chicken kuzhambu oru dosai kaaram kammi"
    )

    assert [
        (item["dish_id"], item["quantity"], item["changes"])
        for item in result["items"]
    ] == [
        ("parotta", 2, ["less spicy"]),
        ("chicken_kuzhambu", 1, ["less spicy"]),
        ("dosai", 1, ["less spicy"]),
    ]


@pytest.mark.parametrize(
    ("transcript", "change", "dish_id"),
    [
        ("kaaram jasthi dosai and parotta", "more spicy", "dosai"),
        ("oru pongal kaaram adhigam", "more spicy", "pongal"),
        ("onion vendam parotta", "no onion", "parotta"),
        ("extra gravy chicken kuzhambu", "extra gravy", "chicken_kuzhambu"),
        ("kaaram kammi dosai and parotta", "less spicy", "dosai"),
    ],
)
def test_modifiers_attach_to_nearest_dish(transcript, change, dish_id):
    result = parse_order(transcript)

    changed = [
        item["dish_id"] for item in result["items"] if change in item["changes"]
    ]
    assert changed == [dish_id]


@pytest.mark.parametrize(
    ("transcript", "intent"),
    [
        ("aamaa", "confirm"),
        ("sari", "confirm"),
        ("haan", "confirm"),
        ("ho", "confirm"),
        ("avunu", "confirm"),
        ("yes", "confirm"),
        ("illa", "reject"),
        ("venam", "reject"),
        ("nahi", "reject"),
        ("kaadu", "reject"),
        ("no", "reject"),
        ("cancel", "cancel"),
        ("bill", "bill"),
        ("bill venum", "bill"),
        ("innoru tea", "add"),
        ("also bring two dosa", "add"),
    ],
)
def test_intents(transcript, intent):
    assert parse_order(transcript)["intent"] == intent


def test_fuzzy_suggestion_and_unknown_dish():
    result = parse_order("biry")
    assert result["items"] == []
    assert result["suggestions"] == [{"heard": "biry", "dish": "Biryani"}]
    assert result["unknown"] == []

    result = parse_order("oru sushi")
    assert result["items"] == []
    assert result["suggestions"] == []
    assert result["unknown"] == ["sushi"]

    result = parse_order("sushi zxqv")
    assert result["unknown"] == ["sushi zxqv"]
