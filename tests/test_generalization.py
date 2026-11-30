import csv
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

import asr
import main
from intent_model import classify_intent, reset_model_cache
from lexicon import MenuLexicon, _basic_romanize
from parser import parse_order
from tools.generate_dataset import generate_rows


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(main, "DATA_DIR", tmp_path)
    monkeypatch.setattr(main, "DATABASE_PATH", tmp_path / "order_sollunga.db")
    with TestClient(main.app) as test_client:
        yield test_client


def test_menu_lexicon_generates_script_to_roman_aliases():
    tamil_name = "\u0baa\u0bb0\u0bcb\u0b9f\u0bcd\u0b9f\u0bbe"
    romanized = _basic_romanize(tamil_name, "tamil")
    lexicon = MenuLexicon(
        [{"id": "test_parotta", "name": tamil_name, "names": {}, "spellings": []}]
    )

    assert romanized
    assert lexicon.search("parotta", limit=1)[0][1]["id"] == "test_parotta"


@pytest.mark.parametrize(
    ("native_name", "script"),
    [
        ("\u0baa\u0bb0\u0bcb\u0b9f\u0bcd\u0b9f\u0bbe", "tamil"),
        ("\u092a\u0930\u093e\u0920\u093e", "hindi"),
        ("\u0c2a\u0c30\u0c3e\u0c1f\u0c3e", "telugu"),
    ],
)
def test_lexicon_transliterates_native_names_for_roman_matching(native_name, script):
    lexicon = MenuLexicon(
        [{"id": "test_parotta", "name": native_name, "names": {}, "spellings": []}]
    )

    assert _basic_romanize(native_name, script)
    assert lexicon.search("parotta", limit=1)[0][1]["id"] == "test_parotta"


def test_posted_menu_dish_is_available_to_parser_immediately(client):
    response = client.post(
        "/api/menu",
        json={
            "name": "Mysore Bonda",
            "price": 45,
            "category": "Snacks",
            "names": {"tamil": "\u0baa\u0bcb\u0ba3\u0bcd\u0b9f\u0bbe"},
        },
    )

    assert response.status_code == 200
    assert response.json()["id"] == "mysore_bonda"
    result = client.post(
        "/api/parse",
        json={"transcript": "two mysore bonda"},
    ).json()
    assert [(item["dish_id"], item["quantity"]) for item in result["items"]] == [
        ("mysore_bonda", 2)
    ]


def test_health_reports_browser_backend(client, monkeypatch):
    monkeypatch.setattr(asr, "ASR_BACKEND", "browser")

    assert client.get("/api/health").json() == {
        "status": "ok",
        "asr_backend": "browser",
        "asr_status": "active",
        "model": None,
        "model_loaded": False,
    }


def test_asr_rejects_unsupported_audio(client):
    response = client.post(
        "/api/asr",
        files={"audio": ("order.mp3", b"audio", "audio/mpeg")},
        data={"language": "ta"},
    )

    assert response.status_code == 415


def test_asr_reports_unavailable_server_model(client, monkeypatch):
    monkeypatch.setattr(asr, "ASR_BACKEND", "whisper")
    monkeypatch.setattr(
        asr,
        "_get_model",
        lambda: (_ for _ in ()).throw(asr.ModelNotLoadedError("model not loaded")),
    )

    response = client.post(
        "/api/asr",
        files={"audio": ("order.webm", b"audio", "audio/webm")},
        data={"language": "ta"},
    )

    assert response.status_code == 503
    assert response.json()["error"] == {
        "code": "http_error",
        "message": "model not loaded",
    }


def test_asr_returns_transcript_and_word_confidence(client, monkeypatch):
    observed = {}

    class FakeWhisper:
        def transcribe(self, audio, **kwargs):
            observed.update(kwargs)
            assert audio.read() == b"audio"
            return (
                [
                    SimpleNamespace(
                        text=" parotta",
                        words=[SimpleNamespace(word=" parotta", probability=0.93)],
                    )
                ],
                SimpleNamespace(language="ta"),
            )

    monkeypatch.setattr(asr, "ASR_BACKEND", "whisper")
    monkeypatch.setattr(asr, "_get_model", lambda: FakeWhisper())
    response = client.post(
        "/api/asr",
        files={"audio": ("order.wav", b"audio", "audio/wav")},
        data={"language": "ta"},
    )

    assert response.status_code == 200
    assert response.json() == {
        "transcript": "parotta",
        "language": "ta",
        "words": [{"word": "parotta", "confidence": 0.93}],
    }
    assert observed["language"] == "ta"
    assert "Parotta" in observed["initial_prompt"]


def test_health_reports_server_model_not_loaded(client, monkeypatch):
    monkeypatch.setattr(asr, "ASR_BACKEND", "whisper")
    monkeypatch.setattr(asr, "_model", None)
    monkeypatch.setattr(asr, "_model_error", None)

    health = client.get("/api/health").json()

    assert health["asr_backend"] == "whisper"
    assert health["asr_status"] == "model not loaded"
    assert health["model_loaded"] is False


def test_intent_model_missing_falls_back_to_rules(monkeypatch, tmp_path):
    monkeypatch.setenv("INTENT_MODEL_PATH", str(tmp_path / "missing.joblib"))
    reset_model_cache()
    try:
        assert classify_intent("bill please") is None
        assert parse_order("bill please")["intent"] == "bill"
    finally:
        reset_model_cache()


def test_intent_model_exceeds_synthetic_held_out_threshold():
    pytest.importorskip("sklearn")
    import joblib
    from sklearn.model_selection import train_test_split

    model_path = Path(__file__).resolve().parents[1] / "model" / "intent.joblib"
    if not model_path.exists():
        pytest.skip("Optional trained intent model has not been generated.")
    rows = list(generate_rows())
    texts = [row["text"] for row in rows]
    intents = [row["intent"] for row in rows]
    _, remaining_texts, _, remaining_intents = train_test_split(
        texts,
        intents,
        test_size=0.30,
        random_state=42,
        stratify=intents,
    )
    test_texts, _, test_intents, _ = train_test_split(
        remaining_texts,
        remaining_intents,
        test_size=0.50,
        random_state=42,
        stratify=remaining_intents,
    )
    model = joblib.load(model_path)

    assert model.score(test_texts, test_intents) >= 0.90


def test_handwritten_intent_set_has_at_least_sixty_phrases():
    dataset = Path(__file__).parent / "data" / "intent_real.csv"
    with dataset.open(encoding="utf-8", newline="") as dataset_file:
        phrases = list(csv.DictReader(dataset_file))

    assert len(phrases) >= 60
    assert len({phrase["intent"] for phrase in phrases}) == 10
    assert all(phrase["text"].strip() for phrase in phrases)
