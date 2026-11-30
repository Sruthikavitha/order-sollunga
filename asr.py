import io
import logging
import os
import threading
from typing import Any

from fastapi import HTTPException

from parser import get_menu

logger = logging.getLogger(__name__)
ASR_BACKEND = os.environ.get("ASR_BACKEND", "browser").strip().lower()
WHISPER_MODEL_NAME = os.environ.get("WHISPER_MODEL", "small").strip() or "small"
_model: Any | None = None
_model_error: str | None = None
_model_lock = threading.Lock()


class ModelNotLoadedError(RuntimeError):
    pass


def _configured_server_backend() -> bool:
    return ASR_BACKEND in {"whisper", "server", "faster-whisper"}


def _get_model() -> Any:
    global _model, _model_error
    if _model is not None:
        return _model

    with _model_lock:
        if _model is not None:
            return _model
        try:
            from faster_whisper import WhisperModel

            _model = WhisperModel(
                WHISPER_MODEL_NAME,
                device="cpu",
                compute_type="int8",
            )
            _model_error = None
        except Exception as error:
            _model_error = str(error)
            logger.warning("Whisper model is not loaded: %s", error)
            raise ModelNotLoadedError("model not loaded") from error
    return _model


def get_asr_health() -> dict[str, Any]:
    if not _configured_server_backend():
        return {
            "asr_backend": "browser",
            "status": "active",
            "model": None,
            "model_loaded": False,
        }
    if _model is not None:
        status = "active"
    elif _model_error:
        status = "model not loaded"
    else:
        status = "model not loaded"
    return {
        "asr_backend": "whisper",
        "status": status,
        "model": WHISPER_MODEL_NAME,
        "model_loaded": _model is not None,
    }


def build_initial_prompt() -> str:
    names = []
    for dish in get_menu():
        names.extend(
            [dish["name"], *dish.get("names", {}).values(), *dish.get("spellings", [])]
        )
    return ", ".join(dict.fromkeys(names))


def transcribe_audio(audio: bytes, language: str) -> dict[str, Any]:
    if not _configured_server_backend():
        raise HTTPException(
            status_code=503,
            detail="Server ASR is disabled; use browser speech recognition.",
        )

    model = _get_model()
    language_code = None if language == "auto" else language
    try:
        segments, info = model.transcribe(
            io.BytesIO(audio),
            language=language_code,
            initial_prompt=build_initial_prompt(),
            word_timestamps=True,
            vad_filter=True,
        )
        transcript_parts = []
        words = []
        for segment in segments:
            transcript_parts.append(segment.text.strip())
            for word in getattr(segment, "words", None) or []:
                words.append(
                    {
                        "word": word.word.strip(),
                        "confidence": round(float(word.probability), 4),
                    }
                )
    except Exception as error:
        logger.exception("Whisper transcription failed")
        raise HTTPException(
            status_code=422, detail="Audio transcription failed."
        ) from error

    return {
        "transcript": " ".join(part for part in transcript_parts if part),
        "language": getattr(info, "language", language),
        "words": words,
    }


def reset_model() -> None:
    global _model, _model_error
    _model = None
    _model_error = None
