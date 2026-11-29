import json
import re
import unicodedata
from pathlib import Path
from typing import Any

from rapidfuzz import fuzz

MENU_PATH = Path(__file__).with_name("menu.json")
with MENU_PATH.open(encoding="utf-8") as menu_file:
    MENU: list[dict[str, Any]] = json.load(menu_file)

NUMBER_WORDS = {
    "oru": 1,
    "ondru": 1,
    "rendu": 2,
    "moonu": 3,
    "naalu": 4,
    "anju": 5,
    "ek": 1,
    "do": 2,
    "teen": 3,
    "char": 4,
    "paanch": 5,
    "okati": 1,
    "aidu": 5,
    "moodu": 3,
    "naalugu": 4,
    "ஒரு": 1,
    "ஒன்று": 1,
    "ரெண்டு": 2,
    "இரண்டு": 2,
    "மூணு": 3,
    "மூன்று": 3,
    "நாலு": 4,
    "நான்கு": 4,
    "அஞ்சு": 5,
    "ஐந்து": 5,
    "एक": 1,
    "दो": 2,
    "तीन": 3,
    "चार": 4,
    "पांच": 5,
    "पाँच": 5,
    "ఒకటి": 1,
    "రెండు": 2,
    "మూడు": 3,
    "నాలుగు": 4,
    "ఐదు": 5,
}
FILLER_WORDS = {
    "a",
    "an",
    "and",
    "anna",
    "akka",
    "bhai",
    "boss",
    "bring",
    "chahiye",
    "get",
    "give",
    "i",
    "ji",
    "kudunga",
    "kavali",
    "lao",
    "me",
    "mujhe",
    "need",
    "order",
    "please",
    "saar",
    "sir",
    "some",
    "thala",
    "to",
    "venum",
    "ven",
    "want",
    "with",
}
MODIFIERS = {
    ("kaaram", "kammi"): "less spicy",
    ("kaaram", "jasthi"): "more spicy",
    ("kaaram", "adhigam"): "more spicy",
    ("onion", "vendam"): "no onion",
    ("extra", "gravy"): "extra gravy",
    ("காரம்", "குறைவு"): "less spicy",
    ("காரம்", "கம்மி"): "less spicy",
    ("காரம்", "அதிகம்"): "more spicy",
    ("வெங்காயம்", "வேண்டாம்"): "no onion",
    ("कम", "तीखा"): "less spicy",
    ("ज्यादा", "तीखा"): "more spicy",
    ("ज़्यादा", "तीखा"): "more spicy",
    ("प्याज", "नहीं"): "no onion",
    ("प्याज़", "नहीं"): "no onion",
    ("ఖారం", "తక్కువ"): "less spicy",
    ("కారం", "తక్కువ"): "less spicy",
    ("కారం", "ఎక్కువ"): "more spicy",
    ("ఖారం", "ఎక్కువ"): "more spicy",
    ("ఉల్లిపాయ", "వద్దు"): "no onion",
    ("उल्लि", "వద్దు"): "no onion",
}
CONFIRM_WORDS = {
    "aamaa",
    "sari",
    "haan",
    "ho",
    "avunu",
    "yes",
    "ஆமா",
    "சரி",
    "हाँ",
    "అవును",
}
REJECT_WORDS = {
    "illa",
    "venam",
    "nahi",
    "kaadu",
    "no",
    "இல்ல",
    "வேண்டாம்",
    "नहीं",
    "కాదు",
}
CONTROL_WORDS = CONFIRM_WORDS | REJECT_WORDS | {
    "cancel",
    "bill",
    "venum",
    "innoru",
}
NUMBER_TOKEN_RE = re.compile(r"^\d+$")


def _normalize_transcript(text: str) -> str:
    normalized = unicodedata.normalize("NFKC", text).lower()
    cleaned = "".join(
        " " if unicodedata.category(character).startswith("P") else character
        for character in normalized
    )
    return " ".join(cleaned.split())


def _tokens(text: str) -> list[str]:
    normalized = _normalize_transcript(text)
    tokens: list[str] = []
    current: list[str] = []
    for character in normalized:
        if character.isalnum() or unicodedata.category(character).startswith("M"):
            current.append(character)
        elif current:
            tokens.append("".join(current))
            current = []
    if current:
        tokens.append("".join(current))
    return tokens


def _menu_aliases() -> dict[int, list[tuple[str, dict[str, Any]]]]:
    aliases: dict[int, list[tuple[str, dict[str, Any]]]] = {}
    for dish in MENU:
        values = [dish["name"], *dish["names"].values(), *dish["spellings"]]
        for value in values:
            parts = tuple(_tokens(value))
            if parts:
                entry = (" ".join(parts), dish)
                candidates = aliases.setdefault(len(parts), [])
                if entry not in candidates:
                    candidates.append(entry)
    return aliases


ALIASES_BY_LENGTH = _menu_aliases()
MAX_ALIAS_LENGTH = max(ALIASES_BY_LENGTH)


def _best_match(parts: tuple[str, ...]) -> tuple[int, dict[str, Any] | None]:
    best_score = 0
    best_dish = None
    phrase = " ".join(parts)
    for alias, dish in ALIASES_BY_LENGTH.get(len(parts), []):
        score = fuzz.ratio(phrase, alias)
        if score > best_score:
            best_score = score
            best_dish = dish
    return best_score, best_dish


def _intent(
    tokens: list[str], modifier_spans: list[tuple[int, int, str]]
) -> str:
    modifier_tokens = {
        position
        for start, end, _ in modifier_spans
        for position in range(start, end)
    }
    intent_tokens = [
        token for index, token in enumerate(tokens) if index not in modifier_tokens
    ]
    if "bill" in intent_tokens:
        return "bill"
    if "cancel" in intent_tokens:
        return "cancel"
    if intent_tokens and intent_tokens[0] == "innoru":
        return "add"
    if any(token in CONFIRM_WORDS for token in intent_tokens):
        return "confirm"
    if any(token in REJECT_WORDS for token in intent_tokens):
        return "reject"
    return "order"


def _modifier_spans(tokens: list[str]) -> list[tuple[int, int, str]]:
    spans = []
    for phrase, change in MODIFIERS.items():
        width = len(phrase)
        for start in range(len(tokens) - width + 1):
            if tuple(tokens[start : start + width]) == phrase:
                spans.append((start, start + width, change))
    return sorted(spans)


def _parse_order(transcript: str) -> tuple[dict[str, Any], float]:
    tokens = _tokens(transcript)
    modifier_spans = _modifier_spans(tokens)
    intent = _intent(tokens, modifier_spans)
    excluded = set()
    for start, end, _ in modifier_spans:
        excluded.update(range(start, end))

    matches = []
    index = 0
    while index < len(tokens):
        if (
            index in excluded
            or tokens[index] in FILLER_WORDS
            or tokens[index] in NUMBER_WORDS
            or tokens[index] in CONTROL_WORDS
            or NUMBER_TOKEN_RE.fullmatch(tokens[index])
        ):
            index += 1
            continue
        candidates = []
        max_length = min(MAX_ALIAS_LENGTH, len(tokens) - index)
        for length in range(1, max_length + 1):
            end = index + length
            if any(position in excluded for position in range(index, end)):
                continue
            score, dish = _best_match(tuple(tokens[index:end]))
            if score >= 50 and dish is not None:
                candidates.append((score, length, dish))
        if not candidates:
            index += 1
            continue
        score, length, dish = max(candidates, key=lambda match: (match[0], match[1]))
        matches.append(
            {
                "start": index,
                "end": index + length,
                "score": score,
                "dish": dish,
                "heard": " ".join(tokens[index : index + length]),
            }
        )
        index += length

    used_tokens = set(excluded)
    for match in matches:
        used_tokens.update(range(match["start"], match["end"]))

    items = []
    suggestions = []
    for match in matches:
        if match["score"] < 80:
            suggestions.append(
                {"heard": match["heard"], "dish": match["dish"]["name"]}
            )
            continue

        quantity = 1
        quantity_index = None
        position = match["start"] - 1
        while position >= 0 and position not in used_tokens:
            if tokens[position] in FILLER_WORDS:
                position -= 1
                continue
            if tokens[position] in NUMBER_WORDS:
                quantity = NUMBER_WORDS[tokens[position]]
                quantity_index = position
            elif NUMBER_TOKEN_RE.fullmatch(tokens[position]):
                quantity = int(tokens[position])
                quantity_index = position
            break
        if quantity_index is not None:
            used_tokens.add(quantity_index)
        items.append(
            {
                "dish_id": match["dish"]["id"],
                "dish": match["dish"]["name"],
                "quantity": quantity,
                "changes": [],
                "_start": match["start"],
                "_end": match["end"],
            }
        )

    accepted_matches = [match for match in matches if match["score"] >= 80]
    for start, end, change in modifier_spans:
        if not items:
            continue
        if accepted_matches and start >= accepted_matches[-1]["end"]:
            targets = items
        else:
            def distance(match: dict[str, Any]) -> int:
                if end <= match["start"]:
                    return match["start"] - end
                if start >= match["end"]:
                    return start - match["end"]
                return 0

            nearest = min(
                range(len(accepted_matches)),
                key=lambda item_index: distance(accepted_matches[item_index]),
            )
            targets = [items[nearest]]
        for item in targets:
            if change not in item["changes"]:
                item["changes"].append(change)

    unknown_indices = set(range(len(tokens))) - used_tokens
    ignored_words = (
        set(FILLER_WORDS)
        | set(NUMBER_WORDS)
        | CONTROL_WORDS
        | {"two", "one", "three", "four", "five"}
    )
    unknown_indices = {
        position
        for position in unknown_indices
        if tokens[position] not in ignored_words
        and not NUMBER_TOKEN_RE.fullmatch(tokens[position])
    }
    unknown = []
    unknown_groups: list[list[int]] = []
    for position in sorted(unknown_indices):
        if unknown_groups and position == unknown_groups[-1][-1] + 1:
            unknown_groups[-1].append(position)
        else:
            unknown_groups.append([position])
    for group in unknown_groups:
        unknown.append(" ".join(tokens[position] for position in group))

    for item in items:
        del item["_start"]
        del item["_end"]
    return (
        {
            "items": items,
            "suggestions": suggestions,
            "unknown": unknown,
            "intent": intent,
        },
        sum(match["score"] for match in matches),
    )


def parse_order(transcript: str) -> dict[str, Any]:
    result, _ = _parse_order(transcript)
    return result


def parse_order_with_alternatives(
    transcript: str, alternatives: list[str]
) -> dict[str, Any]:
    candidates = [transcript, *alternatives]
    best_transcript = candidates[0]
    best_result, best_score = _parse_order(best_transcript)
    for candidate in candidates[1:]:
        result, score = _parse_order(candidate)
        if (len(result["items"]), score) > (len(best_result["items"]), best_score):
            best_transcript = candidate
            best_result = result
            best_score = score
    return {
        **best_result,
        "selected_transcript": best_transcript,
        "match_score": best_score,
    }
