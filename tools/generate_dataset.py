import argparse
import csv
import json
import random
import re
import unicodedata
from pathlib import Path
from typing import Iterator

ROOT = Path(__file__).resolve().parents[1]
MENU_PATH = ROOT / "menu.json"
DEFAULT_OUTPUT = ROOT / "data" / "intent_synthetic.csv"
INTENTS = (
    "order",
    "add",
    "remove",
    "confirm",
    "reject",
    "cancel",
    "bill",
    "menu",
    "price",
    "recommend",
)

NUMBER_PHRASES = [
    "one",
    "two",
    "three",
    "four",
    "five",
    "six",
    "seven",
    "eight",
    "nine",
    "ten",
    "a",
    "an",
    "couple of",
    "oru",
    "ondru",
    "onnu",
    "rendu",
    "randu",
    "moonu",
    "munu",
    "naalu",
    "nalu",
    "anju",
    "aaru",
    "ezhu",
    "ettu",
    "ombodhu",
    "pathu",
    "ஒரு",
    "ஒன்று",
    "ரெண்டு",
    "இரண்டு",
    "மூணு",
    "மூன்று",
    "நாலு",
    "நான்கு",
    "அஞ்சு",
    "ஐந்து",
    "ek",
    "do",
    "teen",
    "char",
    "panch",
    "paanch",
    "एक",
    "दो",
    "तीन",
    "चार",
    "पांच",
    "पाँच",
    "okati",
    "rendu",
    "moodu",
    "naalugu",
    "aidu",
    "ఒకటి",
    "రెండు",
    "మూడు",
    "నాలుగు",
    "ఐదు",
    "1",
    "2",
    "3",
    "4",
    "5",
    "6",
    "7",
    "8",
    "9",
    "10",
]
FILLERS = [
    "",
    "please",
    "boss",
    "sir",
    "anna",
    "please",
    "தயவு செய்து",
    "भाई",
    "దయచేసి",
    "konjam",
    "please",
]
MODIFIERS = [
    "",
    "less spicy",
    "more spicy",
    "no onion",
    "காரம் குறைவு",
    "காரம் அதிகம்",
    "कम तीखा",
    "ఖారం తక్కువ",
    "kaaram kammi",
    "extra gravy",
]
HOMOPHONES = {
    "parotta": ("porotta", "parota"),
    "dosa": ("dosai", "dosha"),
    "idli": ("idly",),
    "biryani": ("biriyani",),
    "tea": ("chai",),
    "coffee": ("kaapi",),
    "vada": ("wada",),
}
INTENT_TEMPLATES = {
    "order": (
        "{filler} {number} {dish} {modifier}",
        "i want {number} {dish} {modifier} {filler}",
        "{dish} {number} please {modifier}",
        "{filler} bring {number} {dish} {modifier}",
        "{number} {dish} venum {modifier}",
        "{number} {dish} வேண்டும் {modifier}",
        "{number} {dish} चाहिए {modifier}",
        "{number} {dish} కావాలి {modifier}",
    ),
    "add": (
        "add {number} {dish} {filler}",
        "also bring {number} {dish}",
        "innoru {dish}",
        "இன்னொரு {dish}",
        "और {number} {dish}",
        "ఇంకో {number} {dish}",
    ),
    "remove": (
        "remove {number} {dish}",
        "take off {dish} from my order",
        "cancel {number} {dish} only",
        "{dish} வேண்டாம்",
        "{dish} मत देना",
        "{dish} వద్దు",
    ),
    "confirm": (
        "yes that is correct",
        "confirm my order",
        "aamaa sari",
        "ஆமா சரி",
        "हाँ सही है",
        "అవును సరే",
    ),
    "reject": (
        "no that is wrong",
        "reject this order",
        "illa venam",
        "இல்ல வேண்டாம்",
        "नहीं गलत है",
        "కాదు వద్దు",
    ),
    "cancel": (
        "cancel the order",
        "please cancel everything",
        "order cancel pannunga",
        "ஆர்டரை ரத்து செய்",
        "ऑर्डर रद्द करो",
        "ఆర్డర్ రద్దు చేయండి",
    ),
    "bill": (
        "bring the bill please",
        "i want to pay the bill",
        "bill venum",
        "பில் வேண்டும்",
        "बिल लाइए",
        "బిల్లు కావాలి",
    ),
    "menu": (
        "show me the menu",
        "what dishes are available",
        "menu kaamikka",
        "மெனு காட்டுங்கள்",
        "मेन्यू दिखाइए",
        "మెనూ చూపించండి",
    ),
    "price": (
        "how much does {dish} cost",
        "tell me the price of {dish}",
        "{dish} evlo",
        "{dish} விலை என்ன",
        "{dish} की कीमत क्या है",
        "{dish} ధర ఎంత",
    ),
    "recommend": (
        "what do you recommend",
        "suggest a good dish",
        "best dish edhu",
        "எது நல்லா இருக்கும்",
        "क्या अच्छा रहेगा",
        "ఏది బాగుంటుంది",
    ),
}


def _noise(text: str, rng: random.Random) -> str:
    if not text:
        return text
    result = text
    if rng.random() < 0.18:
        words = result.split()
        if words:
            word_index = rng.randrange(len(words))
            word = words[word_index]
            if len(word) > 4:
                letter_index = rng.randrange(1, len(word) - 1)
                if rng.random() < 0.5:
                    word = word[:letter_index] + word[letter_index + 1 :]
                else:
                    word = (
                        word[:letter_index]
                        + word[letter_index + 1]
                        + word[letter_index]
                        + word[letter_index + 2 :]
                    )
                words[word_index] = word
                result = " ".join(words)
    if rng.random() < 0.14:
        result = re.sub(r"\s+", "", result, count=1)
    if rng.random() < 0.12:
        result = result.replace("aa", "a").replace("oo", "u")
    if rng.random() < 0.12:
        for spelling, variants in HOMOPHONES.items():
            if re.search(rf"\b{spelling}\b", result, flags=re.IGNORECASE):
                result = re.sub(
                    rf"\b{spelling}\b",
                    rng.choice(variants),
                    result,
                    count=1,
                    flags=re.IGNORECASE,
                )
                break
    return unicodedata.normalize("NFC", result)


def generate_rows(
    rows_per_intent: int = 2200, seed: int = 42
) -> Iterator[dict[str, str]]:
    menu = json.loads(MENU_PATH.read_text(encoding="utf-8"))
    rng = random.Random(seed)
    for intent in INTENTS:
        templates = INTENT_TEMPLATES[intent]
        for index in range(rows_per_intent):
            dish = menu[index % len(menu)]
            names = [
                dish["name"],
                *dish.get("names", {}).values(),
                *dish.get("spellings", []),
            ]
            dish_name = names[(index // len(menu)) % len(names)]
            template = templates[index % len(templates)]
            phrase = template.format(
                filler=FILLERS[(index // 3) % len(FILLERS)],
                number=NUMBER_PHRASES[(index // 2) % len(NUMBER_PHRASES)],
                dish=dish_name,
                modifier=MODIFIERS[(index // 5) % len(MODIFIERS)],
            )
            yield {"text": _noise(" ".join(phrase.split()), rng), "intent": intent}


def write_dataset(output: Path, rows_per_intent: int = 2200) -> int:
    output.parent.mkdir(parents=True, exist_ok=True)
    count = 0
    with output.open("w", encoding="utf-8", newline="") as dataset_file:
        writer = csv.DictWriter(dataset_file, fieldnames=["text", "intent"])
        writer.writeheader()
        for row in generate_rows(rows_per_intent=rows_per_intent):
            writer.writerow(row)
            count += 1
    return count


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate synthetic order intents.")
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--rows-per-intent", type=int, default=2200)
    args = parser.parse_args()
    print(
        f"Wrote {write_dataset(args.output, args.rows_per_intent)} rows to {args.output}"
    )


if __name__ == "__main__":
    main()
