import math
import re
import unicodedata
from collections import Counter
from typing import Any

from rapidfuzz.fuzz import ratio

try:
    from indic_transliteration import sanscript
except ImportError:
    sanscript = None

try:
    import jellyfish
except ImportError:
    jellyfish = None

TOKEN_RE = re.compile(r"\w+", re.UNICODE)
SCRIPTS = {
    "tamil": sanscript.TAMIL if sanscript else None,
    "hindi": sanscript.DEVANAGARI if sanscript else None,
    "telugu": sanscript.TELUGU if sanscript else None,
}
SCRIPT_ROMANIZATION = {
    "tamil": {
        **dict(
            zip(
                "கஙசஜஞடணதநபமயரலவழளறன",
                (
                    "k",
                    "ng",
                    "ch",
                    "j",
                    "ny",
                    "T",
                    "N",
                    "t",
                    "n",
                    "p",
                    "m",
                    "y",
                    "r",
                    "l",
                    "v",
                    "zh",
                    "L",
                    "R",
                    "n",
                ),
            )
        ),
        **dict(
            zip(
                "அஆஇஈஉஊஎஏஐஒஓஔ",
                (
                    "a",
                    "aa",
                    "i",
                    "ii",
                    "u",
                    "uu",
                    "e",
                    "E",
                    "ai",
                    "o",
                    "O",
                    "au",
                ),
            )
        ),
        **dict(
            zip(
                "ாிீுூெேைொோௌ்",
                (
                    "aa",
                    "i",
                    "ii",
                    "u",
                    "uu",
                    "e",
                    "E",
                    "ai",
                    "o",
                    "O",
                    "au",
                    "",
                ),
            )
        ),
        "ஃ": "H",
    },
    "hindi": {
        **dict(
            zip(
                "कखगघङचछजझञटठडढणतथदधनपफबभमयरलवशषसह",
                (
                    "k",
                    "kh",
                    "g",
                    "gh",
                    "N",
                    "ch",
                    "chh",
                    "j",
                    "jh",
                    "ny",
                    "T",
                    "Th",
                    "D",
                    "Dh",
                    "N",
                    "t",
                    "th",
                    "d",
                    "dh",
                    "n",
                    "p",
                    "ph",
                    "b",
                    "bh",
                    "m",
                    "y",
                    "r",
                    "l",
                    "v",
                    "sh",
                    "Sh",
                    "s",
                    "h",
                ),
            )
        ),
        **dict(
            zip(
                "अआइईउऊऋएऐओऔ",
                (
                    "a",
                    "aa",
                    "i",
                    "ii",
                    "u",
                    "uu",
                    "R^i",
                    "e",
                    "ai",
                    "o",
                    "au",
                ),
            )
        ),
        **dict(
            zip(
                "ािीुूृेैोौ्",
                (
                    "aa",
                    "i",
                    "ii",
                    "u",
                    "uu",
                    "R^i",
                    "e",
                    "ai",
                    "o",
                    "au",
                    "",
                ),
            )
        ),
        "ं": "M",
        "ः": "H",
    },
    "telugu": {
        **dict(
            zip(
                "కఖగఘఙచఛజఝఞటఠడఢణతథదధనపఫబభమయరలవశషసహ",
                (
                    "k",
                    "kh",
                    "g",
                    "gh",
                    "N",
                    "ch",
                    "chh",
                    "j",
                    "jh",
                    "ny",
                    "T",
                    "Th",
                    "D",
                    "Dh",
                    "N",
                    "t",
                    "th",
                    "d",
                    "dh",
                    "n",
                    "p",
                    "ph",
                    "b",
                    "bh",
                    "m",
                    "y",
                    "r",
                    "l",
                    "v",
                    "sh",
                    "Sh",
                    "s",
                    "h",
                ),
            )
        ),
        **dict(
            zip(
                "అఆఇఈఉఊఋఎఏఐఒఓఔ",
                (
                    "a",
                    "aa",
                    "i",
                    "ii",
                    "u",
                    "uu",
                    "R^i",
                    "e",
                    "E",
                    "ai",
                    "o",
                    "O",
                    "au",
                ),
            )
        ),
        **dict(
            zip(
                "ాిీుూృెేైొోౌ్",
                (
                    "aa",
                    "i",
                    "ii",
                    "u",
                    "uu",
                    "R^i",
                    "e",
                    "E",
                    "ai",
                    "o",
                    "O",
                    "au",
                    "",
                ),
            )
        ),
        "ం": "M",
        "ః": "H",
    },
}


def _tokens(text: str) -> tuple[str, ...]:
    normalized = unicodedata.normalize("NFKC", text).lower()
    return tuple(TOKEN_RE.findall(normalized))


def _ascii_roman(text: str) -> str:
    decomposed = unicodedata.normalize("NFKD", text.lower())
    return "".join(character for character in decomposed if character.isascii())


def _script_for(text: str) -> str | None:
    for character in text:
        codepoint = ord(character)
        if 0x0B80 <= codepoint <= 0x0BFF:
            return "tamil"
        if 0x0900 <= codepoint <= 0x097F:
            return "hindi"
        if 0x0C00 <= codepoint <= 0x0C7F:
            return "telugu"
    return None


def _transliterations(text: str) -> set[str]:
    script = _script_for(text)
    if sanscript is None:
        if script is None:
            return set()
        return {_basic_romanize(text, script)}

    if script is not None:
        source = SCRIPTS[script]
        roman = sanscript.transliterate(text, source, sanscript.ITRANS)
        romanizations = {roman}
    else:
        romanizations = {text}
        source = sanscript.ITRANS

    variants = set(romanizations)
    for roman in romanizations:
        for target in SCRIPTS.values():
            if target is not None:
                variants.add(
                    sanscript.transliterate(
                        roman, source if script is None else sanscript.ITRANS, target
                    )
                )
    return variants


def _basic_romanize(text: str, script: str) -> str:
    mapping = SCRIPT_ROMANIZATION[script]
    output = []
    for character in text:
        if character in mapping:
            roman = mapping[character]
            if character in "ािीुूृेैोौாிீுூெேைொோௌాిీుూృెేైొోౌ":
                if output and output[-1].endswith("a"):
                    output[-1] = output[-1][:-1]
                output.append(roman)
            elif character in "्்":
                if output and output[-1].endswith("a"):
                    output[-1] = output[-1][:-1]
            elif (
                character
                in "कखगघङचछजझञटठडढणतथदधनपफबभमयरलवशषसहகஙசஜஞடணதநபமயரலவழளறனకఖగఘఙచఛజఝఞటఠడఢణతథదధనపఫబభమయరలవశషసహ"
            ):
                output.append(f"{roman}a")
            else:
                output.append(roman)
        else:
            output.append(character)
    return "".join(output)


def _phonetic_keys(text: str) -> set[str]:
    roman = re.sub(r"[^a-z0-9 ]", "", _ascii_roman(text))
    base = re.sub(r"(.)\1+", r"\1", roman)
    base = base.replace("th", "t").replace("zh", "r").replace("l", "r")
    base = base.replace("v", "w").replace("aa", "a")
    keys = {base}
    if len(base) >= 5:
        keys.add(re.sub(r"[aeiou]", "", base))
    if jellyfish is not None and len(base) >= 4:
        metaphone = jellyfish.metaphone(base)
        if metaphone:
            keys.add(metaphone.lower())
    return keys


def _char_ngrams(text: str) -> set[str]:
    padded = f"  {text.lower()}  "
    return {
        padded[start : start + size]
        for size in range(2, 5)
        for start in range(len(padded) - size + 1)
    }


class MenuLexicon:
    def __init__(self, menu: list[dict[str, Any]]) -> None:
        self.aliases: list[tuple[str, tuple[str, ...], dict[str, Any], set[str]]] = []
        seen: set[tuple[str, str]] = set()
        for dish in menu:
            source_aliases = [
                dish["name"],
                *dish.get("names", {}).values(),
                *dish.get("spellings", []),
            ]
            aliases = list(dict.fromkeys(source_aliases))
            for alias in source_aliases:
                aliases.extend(
                    candidate
                    for candidate in sorted(_transliterations(alias))
                    if candidate not in aliases
                )
            for alias in aliases:
                parts = _tokens(alias)
                normalized = " ".join(parts)
                if not parts or (dish["id"], normalized) in seen:
                    continue
                seen.add((dish["id"], normalized))
                phonetic_keys: set[str] = set()
                for roman in _transliterations(alias):
                    phonetic_keys.update(_phonetic_keys(roman))
                if not phonetic_keys:
                    phonetic_keys.add(normalized)
                self.aliases.append((normalized, parts, dish, phonetic_keys))

        self.max_alias_length = max(
            (len(parts) for _, parts, _, _ in self.aliases), default=1
        )
        self.document_ngrams = [_char_ngrams(alias) for alias, _, _, _ in self.aliases]
        document_frequency: Counter[str] = Counter()
        for grams in self.document_ngrams:
            document_frequency.update(grams)
        document_count = max(len(self.document_ngrams), 1)
        self.idf = {
            gram: math.log((1 + document_count) / (1 + frequency)) + 1
            for gram, frequency in document_frequency.items()
        }
        self.alias_vectors = [self._vector(grams) for grams in self.document_ngrams]

    def _vector(self, grams: set[str]) -> dict[str, float]:
        weights = {gram: self.idf[gram] for gram in grams if gram in self.idf}
        norm = math.sqrt(sum(weight * weight for weight in weights.values()))
        if norm:
            return {gram: weight / norm for gram, weight in weights.items()}
        return {}

    def search(self, phrase: str, limit: int = 5) -> list[tuple[float, dict[str, Any]]]:
        normalized = " ".join(_tokens(phrase))
        query_grams = _char_ngrams(normalized)
        query_vector = self._vector(query_grams)
        query_keys = _phonetic_keys(phrase)
        best_by_dish: dict[str, tuple[float, dict[str, Any]]] = {}

        for alias_index, (alias, _, dish, alias_keys) in enumerate(self.aliases):
            phonetic_score = max(
                (
                    _ratio(query_key, alias_key)
                    for query_key in query_keys
                    for alias_key in alias_keys
                ),
                default=0,
            )
            vector = self.alias_vectors[alias_index]
            cosine_score = (
                sum(
                    weight * vector.get(gram, 0)
                    for gram, weight in query_vector.items()
                )
                * 100
            )
            score = max(phonetic_score, cosine_score)
            prior = best_by_dish.get(dish["id"])
            if prior is None or score > prior[0]:
                best_by_dish[dish["id"]] = (score, dish)

        return sorted(
            best_by_dish.values(), key=lambda result: result[0], reverse=True
        )[:limit]


def _ratio(left: str, right: str) -> float:
    return float(ratio(left, right))
