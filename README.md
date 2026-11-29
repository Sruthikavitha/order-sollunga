# Order Sollunga

Order Sollunga is a minimal restaurant ordering application starter with a FastAPI backend, a static frontend, a SQLite database, and a WebSocket endpoint for future live updates.

## How to run

Run the app with Docker Compose:

```sh
docker compose up
```

Then open [http://localhost:8000](http://localhost:8000). The voice-order screen is available at `/table/{n}`. It uses the browser's Web Speech APIs and sends recognized speech and its alternatives to `POST /api/parse`; the parser supports native-script Tamil, Hindi, and Telugu. Add `?debug=1` to the table URL to show language, alternatives, and parse details. Confirmed orders are stored in SQLite and shown live at `/kitchen`, where tickets can be completed and printed.

## Known limitations

Kitchen ticket printing uses the browser's print dialog; there is no kitchen printer integration or owner dashboard yet. Speech recognition availability and language support depend on the browser. No `.env` file, API keys, or external AI services are required.
