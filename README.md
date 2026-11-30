# Order Sollunga

Order Sollunga is a minimal restaurant ordering application starter with a FastAPI backend, a static frontend, a SQLite database, and a WebSocket endpoint for future live updates.

## How to run

Run the app with Docker Compose:

```sh
docker compose up
```

Then open [http://localhost:8000](http://localhost:8000). The voice-order screen is available at `/table/{n}`. The default ASR backend uses the browser's Web Speech API; parser intent and menu matching run locally, without an LLM or API key. Add `?debug=1` to the table URL to show language, alternatives, and parse details. Confirmed orders are stored in SQLite and shown live at `/kitchen`, where tickets can be completed and printed. The database and optional Whisper model cache persist under `./data`.

### Optional local Whisper and intent model

The default image installs only `requirements.txt` and needs no credentials:

```sh
docker compose up --build
```

To include faster-whisper, scikit-learn, Indic transliteration, and Jellyfish:

```sh
docker compose build --build-arg ML=1
```

Then set `ASR_BACKEND=whisper` in the environment and run `docker compose up`. `WHISPER_MODEL` defaults to `small`; model weights are downloaded on the first server-ASR request and cached under `/data/huggingface`. Without the ML extras, or when the model cannot load, the customer page uses browser speech recognition. Check `/api/health` for the configured backend and model status.

The committed character n-gram intent model was generated with:

```sh
python tools/generate_dataset.py
python tools/train_intent.py
```

Training requires `requirements-ml.txt`. The generated synthetic dataset goes to `data/intent_synthetic.csv`; the independently handwritten evaluation phrases live in `tests/data/intent_real.csv`.

### ASR evaluation

Add recorded `.wav` or `.webm` clips and matching same-stem `.txt` transcripts under `tests/audio/`. Use names such as `sample.ta.wav` / `sample.ta.txt` to supply a `ta`, `hi`, or `te` language hint; otherwise evaluation uses automatic detection. To optionally evaluate public FLEURS samples, install `datasets` separately and run `python tools/evaluate_asr.py --fleurs`. Browser API transcripts can be supplied as a CSV with `audio_path,transcript` columns using `--browser-csv`; evaluation compares WER and menu-parser dish-level accuracy against the same references.

See [docs/EVALUATION.md](docs/EVALUATION.md) for measured intent results and ASR data that has not yet been evaluated.

## Known limitations

Kitchen ticket printing uses the browser's print dialog; there is no kitchen printer integration or owner dashboard yet. Browser speech-recognition availability and language support depend on the browser. Server Whisper runs locally after downloading model weights; no LLM, external AI API, `.env` file, or API key is required.
