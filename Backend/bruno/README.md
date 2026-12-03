# PDF RAG Chatbot API

Open this folder as a Bruno collection and start the FastAPI app from `Backend` with `uvicorn main:app --reload`. Requests target `http://localhost:8000`; change the URLs if the app uses another host or port.

The collection mirrors the routes registered in `main.py`:

- `GET /` — API name, status, and supported retrieval modes.
- `GET /api/health` — health status.
- `POST /api/retrieve` — search documents with `question` and optional `k` (1–100), `mode` (`dense` by default), and `rerank` (false by default).
- `POST /api/chat` — answer a `question`; reranks by default when configured. Set `rerank` to `false` to disable it. Requires `N8N_CHAT_WEBHOOK_URL` and configured document retrieval.
