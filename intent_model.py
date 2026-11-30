import logging
import os
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)
MODEL_PATH = Path(
    os.environ.get(
        "INTENT_MODEL_PATH",
        str(Path(__file__).with_name("model") / "intent.joblib"),
    )
)
_loaded_path: Path | None = None
_model: Any | None = None


def load_intent_model() -> Any | None:
    global _loaded_path, _model
    model_path = Path(
        os.environ.get(
            "INTENT_MODEL_PATH",
            str(Path(__file__).with_name("model") / "intent.joblib"),
        )
    )
    if _loaded_path == model_path:
        return _model

    _loaded_path = model_path
    _model = None
    try:
        import joblib

        _model = joblib.load(model_path)
    except (ImportError, OSError, ValueError, EOFError) as error:
        logger.info(
            "Intent model unavailable; using rule-based intent fallback: %s", error
        )
    return _model


def classify_intent(text: str) -> tuple[str, float] | None:
    model = load_intent_model()
    if model is None:
        return None

    try:
        probabilities = model.predict_proba([text])[0]
        best_index = int(probabilities.argmax())
        return str(model.classes_[best_index]), float(probabilities[best_index])
    except (AttributeError, IndexError, TypeError, ValueError) as error:
        logger.warning("Intent model prediction failed; using rules: %s", error)
        return None


def reset_model_cache() -> None:
    global _loaded_path, _model
    _loaded_path = None
    _model = None
