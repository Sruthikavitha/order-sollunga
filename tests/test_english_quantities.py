import pytest

from parser import parse_order


@pytest.mark.parametrize(
    ("transcript", "dish_id", "quantity"),
    [
        ("one parotta", "parotta", 1),
        ("two Parotta", "parotta", 2),
        ("three parotta", "parotta", 3),
        ("four parotta", "parotta", 4),
        ("five parotta", "parotta", 5),
        ("six parotta", "parotta", 6),
        ("seven parotta", "parotta", 7),
        ("eight parotta", "parotta", 8),
        ("nine parotta", "parotta", 9),
        ("ten parotta", "parotta", 10),
        ("a parotta", "parotta", 1),
        ("an idli", "idli", 1),
        ("couple of parotta", "parotta", 2),
        ("half parotta", "parotta", 1),
    ],
)
def test_english_number_words(transcript, dish_id, quantity):
    result = parse_order(transcript)

    assert [(item["dish_id"], item["quantity"]) for item in result["items"]] == [
        (dish_id, quantity)
    ]
    assert result["suggestions"] == []
    assert result["unknown"] == []


@pytest.mark.parametrize(
    ("number", "quantity"),
    [
        ("onnu", 1),
        ("rendu", 2),
        ("randu", 2),
        ("moonu", 3),
        ("munu", 3),
        ("naalu", 4),
        ("nalu", 4),
        ("anju", 5),
        ("aaru", 6),
        ("ezhu", 7),
        ("ettu", 8),
        ("ombodhu", 9),
        ("pathu", 10),
        ("ek", 1),
        ("do", 2),
        ("teen", 3),
        ("char", 4),
        ("panch", 5),
    ],
)
def test_roman_tamil_and_hindi_number_variants(number, quantity):
    result = parse_order(f"{number} parotta")

    assert [(item["dish_id"], item["quantity"]) for item in result["items"]] == [
        ("parotta", quantity)
    ]


@pytest.mark.parametrize(
    ("transcript", "quantity"),
    [
        ("2 parotta", 2),
        ("2 x parotta", 2),
        ("parotta two", 2),
        ("parotta 2", 2),
        ("parotta x 2", 2),
        ("parotta couple of", 2),
    ],
)
def test_quantity_before_and_after_dish(transcript, quantity):
    result = parse_order(transcript)

    assert [(item["dish_id"], item["quantity"]) for item in result["items"]] == [
        ("parotta", quantity)
    ]


def test_multiple_dishes_with_different_quantities_and_modifier():
    result = parse_order("two parotta and one dosa less spicy")

    assert [
        (item["dish_id"], item["quantity"], item["changes"])
        for item in result["items"]
    ] == [
        ("parotta", 2, ["less spicy"]),
        ("dosai", 1, ["less spicy"]),
    ]


def test_adjacent_quantity_prefixes_do_not_attach_to_previous_dish():
    result = parse_order("3 idli 2 vada, no onion")

    assert [
        (item["dish_id"], item["quantity"], item["changes"])
        for item in result["items"]
    ] == [
        ("idli", 3, ["no onion"]),
        ("vada", 2, ["no onion"]),
    ]


def test_postposed_and_preposed_quantities_in_one_order():
    result = parse_order("parotta two and 3 dosa")

    assert [
        (item["dish_id"], item["quantity"]) for item in result["items"]
    ] == [("parotta", 2), ("dosai", 3)]
