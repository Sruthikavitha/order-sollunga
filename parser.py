import json
import re
import unicodedata
from pathlib import Path
from typing import Any

from intent_model import classify_intent
from lexicon import MenuLexicon

MENU_PATH = Path(__file__).with_name("menu.json")
with MENU_PATH.open(encoding="utf-8") as menu_file:
    MENU: list[dict[str, Any]] = json.load(menu_file)

NUMBER_WORDS = {
    "one": 1,
    "two": 2,
    "three": 3,
    "four": 4,
    "five": 5,
    "six": 6,
    "seven": 7,
    "eight": 8,
    "nine": 9,
    "ten": 10,
    "a": 1,
    "an": 1,
    "couple": 2,
    "oru": 1,
    "ondru": 1,
    "onnu": 1,
    "rendu": 2,
    "moonu": 3,
    "naalu": 4,
    "anju": 5,
    "onnu": 1,
    "randu": 2,
    "munu": 3,
    "nalu": 4,
    "aaru": 6,
    "ezhu": 7,
    "ettu": 8,
    "ombodhu": 9,
    "pathu": 10,
    "ek": 1,
    "do": 2,
    "teen": 3,
    "char": 4,
    "panch": 5,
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
    "and",
    "anna",
    "akka",
    "bhai",
    "boss",
    "bring",
    "chahiye",
    "get",
    "give",
    "half",
    "i",
    "ji",
    "kudunga",
    "kavali",
    "lao",
    "me",
    "mujhe",
    "need",
    "of",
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
    "x",
}
MODIFIERS = {
    ("kaaram", "kammi"): "less spicy",
    ("kaaram", "jasthi"): "more spicy",
    ("kaaram", "adhigam"): "more spicy",
    ("onion", "vendam"): "no onion",
    ("no", "onion"): "no onion",
    ("less", "spicy"): "less spicy",
    ("more", "spicy"): "more spicy",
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
ACCEPT_THRESHOLD = 80
SUGGEST_THRESHOLD = 70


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


LEXICON = MenuLexicon(MENU)
ALIASES_BY_LENGTH = _menu_aliases()
MAX_ALIAS_LENGTH = LEXICON.max_alias_length


def set_menu(menu: list[dict[str, Any]]) -> None:
    global LEXICON, MAX_ALIAS_LENGTH, ALIASES_BY_LENGTH
    MENU.clear()
    MENU.extend(menu)
    LEXICON = MenuLexicon(MENU)
    ALIASES_BY_LENGTH = _menu_aliases()
    MAX_ALIAS_LENGTH = LEXICON.max_alias_length


def get_menu() -> list[dict[str, Any]]:
    return json.loads(json.dumps(MENU, ensure_ascii=False))


def _best_match(parts: tuple[str, ...]) -> tuple[int, dict[str, Any] | None]:
    matches = LEXICON.search(" ".join(parts), limit=1)
    if not matches:
        return 0, None
    score, dish = matches[0]
    return round(score), dish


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
    if any(token in {"add", "also"} for token in intent_tokens):
        return "add"
    if intent_tokens and intent_tokens[0] == "innoru":
        return "add"
    if any(token in CONFIRM_WORDS for token in intent_tokens):
        return "confirm"
    if any(token in REJECT_WORDS for token in intent_tokens):
        return "reject"
    if modifier_spans:
        return "order"
    explicit_action = {"remove", "cancel"}
    if any(token in explicit_action for token in intent_tokens):
        predicted_intent = classify_intent(" ".join(tokens))
        if predicted_intent is not None and predicted_intent[1] >= 0.65:
            return predicted_intent[0]
    elif any(
        token in NUMBER_WORDS or NUMBER_TOKEN_RE.fullmatch(token)
        for token in intent_tokens
    ):
        return "order"
    predicted_intent = classify_intent(" ".join(intent_tokens))
    if predicted_intent is not None:
        intent, confidence = predicted_intent
        if confidence >= 0.65:
            return intent
    return "order"


def _modifier_spans(tokens: list[str]) -> list[tuple[int, int, str]]:
    spans = []
    for phrase, change in MODIFIERS.items():
        width = len(phrase)
        for start in range(len(tokens) - width + 1):
            if tuple(tokens[start : start + width]) == phrase:
                spans.append((start, start + width, change))
    return sorted(spans)


def _quantity_at(tokens: list[str], position: int) -> int | None:
    token = tokens[position]
    if token in NUMBER_WORDS:
        return NUMBER_WORDS[token]
    if NUMBER_TOKEN_RE.fullmatch(token):
        return int(token)
    return None


def _quantity_before(
    tokens: list[str], start: int, occupied_tokens: set[int]
) -> tuple[int, int] | None:
    position = start - 1
    while position >= 0:
        if position in occupied_tokens or tokens[position] == "and":
            return None
        if tokens[position] in FILLER_WORDS:
            position -= 1
            continue
        quantity = _quantity_at(tokens, position)
        if quantity is not None:
            return quantity, position
        return None
    return None


def _quantity_after(
    tokens: list[str], end: int, limit: int, occupied_tokens: set[int]
) -> tuple[int, int] | None:
    position = end
    while position < limit:
        if position in occupied_tokens or tokens[position] == "and":
            return None
        if tokens[position] == "x":
            position += 1
            continue
        quantity = _quantity_at(tokens, position)
        if quantity is not None:
            return quantity, position
        return None
    return None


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
        max_length = min(MAX_ALIAS_LENGTH + 1, len(tokens) - index)
        for length in range(1, max_length + 1):
            end = index + length
            if any(position in excluded for position in range(index, end)):
                continue
            score, dish = _best_match(tuple(tokens[index:end]))
            if score >= SUGGEST_THRESHOLD and dish is not None:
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

    if intent == "add" and not any(
        token in {"add", "also", "innoru"} for token in tokens
    ):
        intent = "order"

    used_tokens = set(excluded)
    for match in matches:
        used_tokens.update(range(match["start"], match["end"]))

    quantities_before = {}
    for match_index, match in enumerate(matches):
        if match["score"] >= ACCEPT_THRESHOLD:
            quantity = _quantity_before(tokens, match["start"], used_tokens)
            if quantity is not None:
                quantities_before[match_index] = quantity
                used_tokens.add(quantity[1])

    items = []
    suggestions = []
    for match_index, match in enumerate(matches):
        if match["score"] < ACCEPT_THRESHOLD:
            suggestions.append(
                {"heard": match["heard"], "dish": match["dish"]["name"]}
            )
            continue

        quantity_and_position = quantities_before.get(match_index)
        if quantity_and_position is None:
            next_start = (
                matches[match_index + 1]["start"]
                if match_index + 1 < len(matches)
                else len(tokens)
            )
            quantity_and_position = _quantity_after(
                tokens, match["end"], next_start, used_tokens
            )
            if quantity_and_position is not None:
                used_tokens.add(quantity_and_position[1])
        quantity = quantity_and_position[0] if quantity_and_position else 1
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

    accepted_matches = [
        match for match in matches if match["score"] >= ACCEPT_THRESHOLD
    ]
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
        if (
            len(result["items"]),
            score,
            len(candidate),
        ) > (len(best_result["items"]), best_score, len(best_transcript)):
            best_transcript = candidate
            best_result = result
            best_score = score
    return {
        **best_result,
        "selected_transcript": best_transcript,
        "match_score": best_score,
    }
