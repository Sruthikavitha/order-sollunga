# Order Sollunga

Voice-first restaurant ordering that turns multilingual speech into confirmed kitchen tickets, with no LLM or chatbot API.

## Problem

Customers may not know a restaurant's menu names or be comfortable ordering in English. Order Sollunga lets them speak naturally in Tamil, Hindi, Telugu, or English, checks the parsed order with them before it is sent, and shows the confirmed ticket to the kitchen.

## Screenshots

These are placeholders for screenshots of the running application.

![Customer voice-order screen screenshot placeholder](docs/img/customer-screen-placeholder.svg)

![Kitchen ticket screen screenshot placeholder](docs/img/kitchen-screen-placeholder.svg)

Replace the placeholder artwork with captured screenshots in `docs/img/`.

## How it works

1. The customer opens their table page, chooses a language or Auto, and presses and holds the microphone button.
2. The browser recognizes speech by default. When optional server ASR is enabled, the browser records audio and sends it to the local Whisper endpoint; browser recognition remains the fallback.
3. The customer page sends the transcript and available alternatives to `/api/parse`.
4. The parser normalizes the transcript, matches dishes from the current menu lexicon, and combines intent-model predictions with deterministic quantity, modifier, and control-word rules.
5. The page displays the parsed items and reads them back. A customer must confirm with YES or a spoken confirmation before the order can be sent; NO allows a correction.
6. `/api/orders` saves confirmed tickets in SQLite and broadcasts them over WebSocket to `/kitchen`. Bill and waiter requests are broadcast to the same kitchen screen.

## Quick start

Run the default, no-keys setup:

```sh
docker compose up --build
```

Open the application at:

- `http://localhost:8000/` — landing page
- `http://localhost:8000/table/5` — customer ordering screen for table 5
- `http://localhost:8000/kitchen` — live kitchen tickets
- `http://localhost:8000/api/health` — backend and ASR status

SQLite data and the optional model cache are stored in the mounted `./data` directory.

## Optional ML mode

ML dependencies are **off by default** (`ML=0`). The default image uses the browser speech API and rule-based intent fallback; it needs no `.env` file, keys, or external AI service.

Build with the optional local ML dependencies:

```sh
docker compose build --build-arg ML=1
```

This adds faster-whisper for local CPU/int8 speech recognition, scikit-learn for the committed intent model, Indic transliteration, and Jellyfish phonetic matching. To enable server ASR, set `ASR_BACKEND=whisper` in `.env` (copy `.env.example` first) and run `docker compose up`. Whisper weights are downloaded on the first ASR request and cached under `/data/huggingface`; they are not downloaded at application import or build time.

## Configuration

The Compose environment defaults are listed in `.env.example`. `ML` is a Docker build argument, not a runtime environment variable.

| Variable | Default | Purpose |
| --- | --- | --- |
| `DATA_DIR` | `/data` | Directory for the SQLite database and persistent application data. |
| `ASR_BACKEND` | `browser` | Speech recognition backend: `browser` or optional local `whisper`. |
| `WHISPER_MODEL` | `small` | faster-whisper model name when server ASR is enabled. |
| `HF_HOME` | `/data/huggingface` | Cache directory for downloaded model files. |
| `INTENT_MODEL_PATH` | `/app/model/intent.joblib` | Path to the optional local intent-classifier artifact. |

## Project structure

```text
.
├── .dockerignore                 Docker build-context exclusions
├── .env.example                  Compose environment defaults
├── .gitignore                    Local, generated, and private-file exclusions
├── Dockerfile                    Default and optional-ML image build
├── LICENSE                       MIT license
├── README.md                     Project setup and usage
├── asr.py                        Lazy local Whisper integration
├── docker-compose.yml            App service, configuration, and data mount
├── intent_model.py               Optional classifier loader and fallback
├── lexicon.py                    Menu alias and phonetic matching
├── main.py                       FastAPI routes, SQLite, and WebSocket
├── menu.json                     Starter multilingual restaurant menu
├── parser.py                     Transcript normalization and order parsing
├── requirements.txt              Lightweight default dependencies
├── requirements-ml.txt           Optional local ML dependencies
├── docs/
│   ├── ARCHITECTURE.md            Request flow and data model
│   ├── EVALUATION.md              Measured intent and ASR evaluation status
│   └── img/
│       ├── customer-screen-placeholder.svg  Customer screenshot placeholder
│       └── kitchen-screen-placeholder.svg   Kitchen screenshot placeholder
├── model/
│   └── intent.joblib             Committed local intent classifier
├── static/
│   ├── customer.html             Customer voice-order interface
│   ├── index.html                Landing page
│   └── kitchen.html              Live kitchen ticket interface
├── tests/
│   ├── __init__.py                Test package marker
│   ├── audio/
│   │   └── .gitkeep              Location for local ASR evaluation clips
│   ├── data/
│   │   └── intent_real.csv       Handwritten intent evaluation phrases
│   ├── test_api.py               Parse and application route tests
│   ├── test_english_quantities.py  English quantity parsing tests
│   ├── test_generalization.py    Lexicon, model, menu, and ASR tests
│   ├── test_native_script.py     Native-script parsing tests
│   ├── test_orders_api.py        Order, kitchen, and action endpoint tests
│   └── test_parser.py            Parser and intent tests
└── tools/
    ├── evaluate_asr.py           WER and dish-level ASR evaluation
    ├── generate_dataset.py       Synthetic intent dataset generator
    └── train_intent.py           Local classifier training and evaluation
```

## Testing

Install the lightweight dependencies and run the complete test suite:

```sh
python -m pip install -r requirements.txt
python -m pytest -q
```

The suite covers API and kitchen flows, quantities and modifiers, multilingual/native-script parsing, runtime menu additions, ASR status and error handling, and intent-model fallback. The held-out synthetic-model test requires scikit-learn; install `requirements-ml.txt` to run it rather than skip it.

## Evaluation

See [docs/EVALUATION.md](docs/EVALUATION.md) for the methodology and ASR evaluation status. On the documented split, synthetic held-out intent accuracy was **0.9988** (synthetic set); accuracy on the independent handwritten phrase set was **0.6569** (handwritten set). These are separate datasets and the synthetic score is not a real-world accuracy estimate. ASR WER and dish-level accuracy have not been measured.

## Limitations

- Browser speech recognition support and language quality vary by browser and device.
- Optional Whisper runs on CPU and downloads its model on first use; startup and transcription can be slow.
- The intent model's synthetic score is substantially higher than its handwritten-set score; recognition quality needs more real restaurant speech evaluation.
- Kitchen printing opens the browser print dialog; there is no printer integration.
- The application has no authentication, multi-restaurant account system, or production operations dashboard.

## Roadmap

- Capture consented audio/transcript pairs and report reproducible ASR results for all supported languages.
- Expand the independently authored multilingual phrase set and improve its measured intent performance.
- Add authentication and restaurant-specific menu management before production deployment.
- Explore direct kitchen printer integration.

## License

This project is distributed under the [MIT License](LICENSE).
