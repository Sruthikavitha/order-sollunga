# Order Sollunga

Order Sollunga is a minimal restaurant ordering application starter with a FastAPI backend, a static frontend, a SQLite database, and a WebSocket endpoint for future live updates.

## How to run

Run the app with Docker Compose:

```sh
docker compose up
```

Then open [http://localhost:8000](http://localhost:8000). The table pages are available at `/table/{n}`, with additional placeholder pages at `/kitchen` and `/owner`.

## Known limitations

The pages and WebSocket endpoint are placeholders; there is no ordering workflow, database-backed application data, or live update broadcasting yet. No `.env` file, API keys, or external AI services are required.
