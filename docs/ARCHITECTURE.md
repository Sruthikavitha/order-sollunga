# Architecture

## Request and ticket flow

```mermaid
flowchart LR
    Browser[Customer browser]
    ASR[Optional local /api/asr]
    Speech[Browser Web Speech API]
    Parse["POST /api/parse"]
    Normalize[Normalize transcript and alternatives]
    Lexicon[Menu-generated lexicon]
    Intent[Optional intent model]
    Rules[Quantity, modifier, and control rules]
    Readback[Display and speak order read-back]
    Confirm{Customer confirms?}
    Orders["POST /api/orders"]
    Actions["POST /api/bill or /api/waiter"]
    SQLite[(SQLite)]
    WS["/ws WebSocket"]
    Kitchen[Kitchen screen]

    Browser --> Speech
    Browser -. "MediaRecorder when enabled" .-> ASR
    Speech --> Browser
    ASR --> Browser
    Browser --> Parse --> Normalize
    Normalize --> Lexicon
    Normalize --> Intent
    Normalize --> Rules
    Lexicon --> Readback
    Intent --> Readback
    Rules --> Readback
    Readback --> Confirm
    Confirm -- Yes --> Orders --> SQLite
    Orders --> WS --> Kitchen
    Confirm -- No --> Browser
    Browser -. "Bill or waiter action" .-> Actions --> WS
```

The customer browser uses the Web Speech API by default. When server ASR is
configured and the optional ML image is installed, the browser records while
the microphone is held and sends the clip to `/api/asr`; Whisper returns a
transcript and per-word confidence. An unavailable server model or recording
path falls back to browser recognition. Both speech paths feed the same parse
and confirmation flow.

`POST /api/parse` normalizes the transcript and any recognition alternatives.
The current SQLite-backed menu generates aliases across the menu's names and
spellings. The lexicon ranks phonetic keys and character n-gram TF-IDF matches.
The optional local intent classifier predicts broad intents; deterministic
rules handle explicit quantities, dish ordering, modifiers, confirmations,
and rejections. Low-confidence or unavailable model predictions use the
rule-based fallback.

The parsed order is shown and spoken back to the customer before submission.
Only a YES tap or recognized confirmation proceeds to `POST /api/orders`.
The backend persists the ticket, then broadcasts it to connected clients over
`/ws`. Bill and waiter requests are also sent to the kitchen as WebSocket
events. The kitchen loads open tickets from `GET /api/orders?status=new` and
updates them as events arrive.

## Data model

The SQLite database is stored under `DATA_DIR` (default `/data` in Docker) and
is mounted from `./data` by Compose.

| Table | Data |
| --- | --- |
| `orders` | Ticket ID, table number, status, order start time, and confirmation time. |
| `order_items` | Ordered dish, quantity, and requested changes for each ticket. |
| `menu_entries` | Runtime menu ID, name, price, category, localized names, and spellings. |
| `asr_feedback` | Rejected transcript, final confirmed items, language, and timestamp; audio is not stored. |

## Design decisions

- **No LLM or chatbot API:** parsing, matching, intent prediction, and server ASR are local components. Server ASR is optional.
- **Menu-driven vocabulary:** aliases are generated from the current menu, so adding a dish does not require code changes.
- **Read-back is mandatory:** parsed items are displayed and spoken, and no order is submitted until the customer explicitly confirms.
- **Graceful fallbacks:** without ML dependencies or a usable Whisper model, rule-based intent handling and browser speech recognition remain available.
- **Audio is transient:** audio is sent to the optional local ASR endpoint for transcription and is not persisted; the feedback table stores text only.
