# Evaluation

## Intent classifier

Measured locally with `python tools/train_intent.py`. The classifier is a
character 2–5-gram TF-IDF and LogisticRegression pipeline.
The 22,000 generated utterances were split stratified by intent into 70%
training, 15% validation, and 15% held-out test data (seed 42). The held-out
score is synthetic and should not be read as an estimate of real restaurant
accuracy.

| Evaluation set | Utterances | Accuracy | Macro precision | Macro recall | Macro F1 |
| --- | ---: | ---: | ---: | ---: | ---: |
| Synthetic held-out test | 3,300 | 0.9988 | 0.999 | 0.999 | 0.999 |
| Handwritten phrases (`tests/data/intent_real.csv`) | 102 | 0.6569 | 0.738 | 0.663 | 0.666 |

The handwritten set was authored separately from the generator templates and
contains Tamil, Hindi, Telugu, English, Romanized phrases, and mixed-language
phrases across all ten intent labels. Its lower measured score is reported
without tuning to conceal the gap. The configured
synthetic held-out accuracy requirement is 0.90 and was met on the synthetic
split only.

## Speech recognition

WER and dish-level ASR accuracy have **not been measured**. At the time of this
evaluation:

- `tests/audio/` contained no audio/transcript pairs.
- FLEURS was not downloaded or evaluated.
- No browser-recognition transcript CSV was supplied.
- faster-whisper was not installed and Whisper-small was not loaded.

No ASR comparison numbers are reported. To measure them, add same-stem
`.wav`/`.webm` and `.txt` files under `tests/audio/` and run
`python tools/evaluate_asr.py`. A filename such as `sample.ta.wav` paired with
`sample.ta.txt` uses the Tamil hint. To include a public sample, install the
optional `datasets` package and run
`python tools/evaluate_asr.py --fleurs --languages ta hi te`. Browser API
transcripts can be joined by audio basename from a CSV with `audio_path` and
`transcript` columns using `--browser-csv`.

The evaluator compares browser API transcripts, Whisper-small without a menu
prompt, and Whisper-small with the current menu prompt on matching references.
It reports word error rate and exact dish-quantity instance accuracy. Browser
transcripts are reported as not run when no corresponding CSV rows exist.
