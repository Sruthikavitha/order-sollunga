# Order Sollunga

Order Sollunga is a minimal restaurant ordering application starter with a FastAPI backend, a static frontend, a SQLite database, and a WebSocket endpoint for future live updates.

## How to run

Run the app with Docker Compose:

```sh
docker compose up
```

Then open [http://localhost:8000](http://localhost:8000). The voice-order screen is available at `/table/{n}`. It uses the browser's Web Speech APIs and sends recognized speech and its alternatives to `POST /api/parse`; the parser supports native-script Tamil, Hindi, and Telugu. Add `?debug=1` to the table URL to show language, alternatives, and parse details. The kitchen and owner pages remain placeholders.

## Known limitations

Orders are parsed and confirmed on the table screen but are not persisted or sent to a kitchen, and there is no live update broadcasting. Speech recognition availability and language support depend on the browser. No `.env` file, API keys, or external AI services are required.
