import argparse
import csv
import json
import re
import sys
import tempfile
import wave
from array import array
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
LANGUAGE_CODES = {"ta": "ta_in", "hi": "hi_in", "te": "te_in"}


def _normalize(text: str) -> list[str]:
    return re.findall(r"\w+", text.lower())


def word_error_rate(reference: str, hypothesis: str) -> float:
    reference_words = _normalize(reference)
    hypothesis_words = _normalize(hypothesis)
    if not reference_words:
        return 0.0 if not hypothesis_words else 1.0
    previous = list(range(len(hypothesis_words) + 1))
    for row, reference_word in enumerate(reference_words, start=1):
        current = [row]
        for column, hypothesis_word in enumerate(hypothesis_words, start=1):
            current.append(
                min(
                    current[-1] + 1,
                    previous[column] + 1,
                    previous[column - 1] + (reference_word != hypothesis_word),
                )
            )
        previous = current
    return previous[-1] / len(reference_words)


def dish_level_accuracy(reference: str, hypothesis: str) -> tuple[int, int]:
    from parser import parse_order

    reference_items = [
        item["dish_id"]
        for item in parse_order(reference)["items"]
        for _ in range(item["quantity"])
    ]
    hypothesis_items = [
        item["dish_id"]
        for item in parse_order(hypothesis)["items"]
        for _ in range(item["quantity"])
    ]
    remaining = list(hypothesis_items)
    correct = 0
    for expected in reference_items:
        if expected in remaining:
            correct += 1
            remaining.remove(expected)
    return correct, max(len(reference_items), len(hypothesis_items))


def _local_samples(audio_dir: Path) -> list[dict[str, Any]]:
    samples = []
    for transcript_path in sorted(audio_dir.glob("*.txt")):
        audio_path = next(
            (
                transcript_path.with_suffix(extension)
                for extension in (".wav", ".webm")
                if transcript_path.with_suffix(extension).is_file()
            ),
            None,
        )
        if audio_path is None:
            continue
        samples.append(
            {
                "id": audio_path.stem,
                "path": str(audio_path),
                "reference": transcript_path.read_text(encoding="utf-8").strip(),
                "language": (
                    audio_path.stem.rsplit(".", 1)[-1]
                    if audio_path.stem.rsplit(".", 1)[-1] in LANGUAGE_CODES
                    else "auto"
                ),
            }
        )
    return samples


def _write_wav(audio: dict[str, Any]) -> str:
    import numpy as np

    samples = np.asarray(audio["array"])
    if samples.ndim > 1:
        samples = samples.mean(axis=1)
    pcm = array("h", (max(-32768, min(32767, int(value * 32767))) for value in samples))
    with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as audio_file:
        path = audio_file.name
    with wave.open(path, "wb") as wav_file:
        wav_file.setnchannels(1)
        wav_file.setsampwidth(2)
        wav_file.setframerate(int(audio["sampling_rate"]))
        wav_file.writeframes(pcm.tobytes())
    return path


def _fleurs_samples(language: str, count: int) -> list[dict[str, Any]]:
    try:
        from datasets import load_dataset
    except ImportError as error:
        raise RuntimeError(
            "FLEURS evaluation requires the optional 'datasets' package."
        ) from error
    dataset = load_dataset("google/fleurs", LANGUAGE_CODES[language], split="test")
    samples = []
    for index, row in enumerate(dataset):
        if index >= count:
            break
        audio = row["audio"]
        path = audio.get("path")
        temporary = False
        if not path or not Path(path).is_file():
            path = _write_wav(audio)
            temporary = True
        samples.append(
            {
                "id": f"fleurs-{language}-{index}",
                "path": path,
                "temporary": temporary,
                "reference": row["transcription"],
                "language": language,
            }
        )
    return samples


def _browser_transcripts(path: Path | None) -> dict[str, str]:
    if path is None:
        return {}
    with path.open(encoding="utf-8", newline="") as transcript_file:
        rows = csv.DictReader(transcript_file)
        required = {"audio_path", "transcript"}
        if not required.issubset(rows.fieldnames or set()):
            raise ValueError("Browser CSV requires audio_path and transcript columns.")
        return {Path(row["audio_path"]).stem: row["transcript"] for row in rows}


def _transcribe(model: Any, path: str, language: str, prompt: str | None) -> str:
    segments, _ = model.transcribe(
        path,
        language=None if language == "auto" else language,
        initial_prompt=prompt,
        vad_filter=True,
    )
    return " ".join(segment.text.strip() for segment in segments).strip()


def _evaluate_samples(
    samples: list[dict[str, Any]],
    model: Any,
    prompt: str,
    browser: dict[str, str],
) -> dict[str, Any]:
    totals = {
        "browser": {
            "errors": 0.0,
            "words": 0,
            "dishes_correct": 0,
            "dishes_total": 0,
            "count": 0,
        },
        "whisper_small": {
            "errors": 0.0,
            "words": 0,
            "dishes_correct": 0,
            "dishes_total": 0,
            "count": 0,
        },
        "whisper_small_menu_prompt": {
            "errors": 0.0,
            "words": 0,
            "dishes_correct": 0,
            "dishes_total": 0,
            "count": 0,
        },
    }

    for sample in samples:
        reference = sample["reference"]
        language = sample["language"]
        hypotheses = {
            "whisper_small": _transcribe(model, sample["path"], language, None),
            "whisper_small_menu_prompt": _transcribe(
                model, sample["path"], language, prompt
            ),
        }
        if sample["id"] in browser:
            hypotheses["browser"] = browser[sample["id"]]
        for backend, hypothesis in hypotheses.items():
            metric = totals[backend]
            reference_count = max(len(_normalize(reference)), 1)
            metric["errors"] += word_error_rate(reference, hypothesis) * reference_count
            metric["words"] += reference_count
            correct, dish_count = dish_level_accuracy(reference, hypothesis)
            metric["dishes_correct"] += correct
            metric["dishes_total"] += dish_count
            metric["count"] += 1

    results = {}
    for backend, metric in totals.items():
        if not metric["count"]:
            results[backend] = "not run (no matching transcripts)"
            continue
        results[backend] = {
            "utterances": metric["count"],
            "wer": metric["errors"] / metric["words"] if metric["words"] else 0.0,
            "dish_level_accuracy": (
                metric["dishes_correct"] / metric["dishes_total"]
                if metric["dishes_total"]
                else None
            ),
            "recognized_dishes": metric["dishes_correct"],
            "reference_dishes": metric["dishes_total"],
        }
    return results


def evaluate(
    languages: list[str],
    fleurs_count: int,
    audio_dir: Path,
    browser_csv: Path | None,
) -> dict[str, Any]:
    samples = _local_samples(audio_dir)
    sources = {"recorded_clips": len(samples)}
    try:
        for language in languages:
            fleurs = _fleurs_samples(language, fleurs_count)
            samples.extend(fleurs)
            sources[f"fleurs_{language}"] = len(fleurs)

        if not samples:
            return {
                "sources": sources,
                "results": "not run (no recorded clips or FLEURS samples selected)",
            }

        from faster_whisper import WhisperModel

        from asr import build_initial_prompt

        browser = _browser_transcripts(browser_csv)
        model = WhisperModel("small", device="cpu", compute_type="int8")
        return {
            "sources": sources,
            "results": _evaluate_samples(
                samples, model, build_initial_prompt(), browser
            ),
        }
    finally:
        for sample in samples:
            if sample.get("temporary"):
                Path(sample["path"]).unlink(missing_ok=True)


def main() -> None:
    parser = argparse.ArgumentParser(description="Measure local Whisper ASR.")
    parser.add_argument("--fleurs", action="store_true")
    parser.add_argument(
        "--languages",
        nargs="+",
        choices=sorted(LANGUAGE_CODES),
        default=["ta", "hi", "te"],
    )
    parser.add_argument("--samples-per-language", type=int, default=20)
    parser.add_argument("--audio-dir", type=Path, default=ROOT / "tests" / "audio")
    parser.add_argument("--browser-csv", type=Path)
    args = parser.parse_args()
    languages = args.languages if args.fleurs else []
    try:
        result = evaluate(
            languages, args.samples_per_language, args.audio_dir, args.browser_csv
        )
    except (ImportError, OSError, RuntimeError, ValueError) as error:
        result = {"error": str(error), "results": "not run"}
    print(json.dumps(result, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
