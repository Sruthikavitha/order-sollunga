import argparse
import csv
import json
import sys
from pathlib import Path
from typing import Any

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score, classification_report
from sklearn.model_selection import train_test_split
from sklearn.pipeline import Pipeline

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tools.generate_dataset import write_dataset  # noqa: E402

REAL_TEST_PATH = ROOT / "tests" / "data" / "intent_real.csv"
DEFAULT_MODEL = ROOT / "model" / "intent.joblib"


def build_pipeline() -> Pipeline:
    return Pipeline(
        [
            (
                "tfidf",
                TfidfVectorizer(
                    analyzer="char",
                    ngram_range=(2, 5),
                    min_df=1,
                    sublinear_tf=True,
                    strip_accents=None,
                ),
            ),
            (
                "classifier",
                LogisticRegression(
                    C=4,
                    max_iter=1000,
                    random_state=42,
                    solver="lbfgs",
                ),
            ),
        ]
    )


def _read_csv(path: Path) -> tuple[list[str], list[str]]:
    with path.open(encoding="utf-8", newline="") as dataset_file:
        rows = list(csv.DictReader(dataset_file))
    return [row["text"] for row in rows], [row["intent"] for row in rows]


def _report(name: str, model: Pipeline, texts: list[str], labels: list[str]) -> float:
    predictions = model.predict(texts)
    accuracy = accuracy_score(labels, predictions)
    print(f"\n{name} accuracy: {accuracy:.4f} ({len(labels)} utterances)")
    print(
        classification_report(
            labels,
            predictions,
            labels=sorted(set(labels)),
            zero_division=0,
            digits=3,
        )
    )
    return float(accuracy)


def train(
    synthetic_path: Path | None = None,
    model_path: Path = DEFAULT_MODEL,
    rows_per_intent: int = 2200,
) -> dict[str, Any]:
    if synthetic_path is None:
        synthetic_path = ROOT / "data" / "intent_synthetic.csv"
        count = write_dataset(synthetic_path, rows_per_intent=rows_per_intent)
        print(f"Generated {count} synthetic training utterances.")

    texts, labels = _read_csv(synthetic_path)
    train_texts, remaining_texts, train_labels, remaining_labels = train_test_split(
        texts,
        labels,
        test_size=0.30,
        random_state=42,
        stratify=labels,
    )
    validation_texts, test_texts, validation_labels, test_labels = train_test_split(
        remaining_texts,
        remaining_labels,
        test_size=0.50,
        random_state=42,
        stratify=remaining_labels,
    )

    model = build_pipeline()
    model.fit(train_texts, train_labels)
    validation_accuracy = _report(
        "Synthetic validation", model, validation_texts, validation_labels
    )
    test_accuracy = _report("Synthetic held-out test", model, test_texts, test_labels)

    real_texts, real_labels = _read_csv(REAL_TEST_PATH)
    real_accuracy = _report(
        "Handwritten real-phrase test", model, real_texts, real_labels
    )

    model.fit(train_texts + validation_texts, train_labels + validation_labels)
    model_path.parent.mkdir(parents=True, exist_ok=True)
    import joblib

    joblib.dump(model, model_path, compress=3)
    results = {
        "synthetic_rows": len(texts),
        "synthetic_validation_accuracy": validation_accuracy,
        "synthetic_test_accuracy": test_accuracy,
        "handwritten_phrase_count": len(real_texts),
        "handwritten_accuracy": real_accuracy,
        "split": {"train": 0.70, "validation": 0.15, "test": 0.15},
        "seed": 42,
    }
    return results


def main() -> None:
    argument_parser = argparse.ArgumentParser(
        description="Train the local intent model."
    )
    argument_parser.add_argument("--dataset", type=Path)
    argument_parser.add_argument("--model", type=Path, default=DEFAULT_MODEL)
    argument_parser.add_argument("--rows-per-intent", type=int, default=2200)
    args = argument_parser.parse_args()
    results = train(args.dataset, args.model, args.rows_per_intent)
    print("\nMeasured evaluation:")
    print(json.dumps(results, indent=2))


if __name__ == "__main__":
    main()
