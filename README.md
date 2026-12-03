# Milo Chat

Milo Chat is a React chat interface backed by a FastAPI service. The backend gets
document evidence from Qdrant using Ollama embeddings, then sends the question and
evidence to the configured n8n chat workflow.

The app searches documents already indexed in Qdrant. It does not provide a PDF
upload feature.

## Requirements

- Python 3.11 or newer
- Node.js 20.19+ or 22.12+
- A reachable Qdrant collection containing the documents to search
- Ollama running with the same embedding model used to index that collection
- An active n8n chat endpoint

For the default settings, the embedding model is `nomic-embed-text` and the Qdrant
collection is `regulatory_docs`. Keep the embedding model and vector dimensions
consistent with the vectors already stored in Qdrant.

## Configure the backend

Create `Backend/.env` with your service settings:

```dotenv
QDRANT_URL=https://your-qdrant-host
QDRANT_API_KEY=your-qdrant-api-key
QDRANT_COLLECTION=regulatory_docs

OLLAMA_BASE_URL=http://localhost:11434
OLLAMA_EMBED_MODEL=nomic-embed-text

N8N_CHAT_WEBHOOK_URL=https://your-n8n-host/webhook/your-chat-endpoint
FRONTEND_ORIGIN=http://localhost:5173
```

Keep API keys and webhook URLs private. The backend loads this file when started
from the `Backend` directory. The n8n endpoint must accept the chat request's
`chatInput` field and return a JSON response.

Make sure Qdrant and n8n are reachable. Start Ollama and pull the embedding model
if it is not already installed:

```sh
ollama pull nomic-embed-text
```

## Run the backend

In a terminal from the project root:

```sh
cd Backend
python -m venv .venv
source .venv/bin/activate       # Windows PowerShell: .venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
uvicorn main:app --reload --host 127.0.0.1 --port 8000
```

Leave this terminal running. The health endpoint is available at
`http://127.0.0.1:8000/api/health`.

## Run the frontend

Open a second terminal from the project root:

```sh
cd Frontend/ChatBot
npm ci
npm run dev
```

Open the local URL printed by Vite, normally `http://localhost:5173`. The Vite
development server proxies `/api` requests to `http://127.0.0.1:8000`, so no
frontend environment file is needed for the default setup. If the backend uses a
different address, set `VITE_BACKEND_ORIGIN` in `Frontend/ChatBot/.env.local`.

## Verify the app

Check that the backend is running:

```sh
curl http://127.0.0.1:8000/api/health
```

Then send a chat message in the browser. You can also check retrieval directly:

```sh
curl -X POST http://127.0.0.1:8000/api/retrieve \
  -H 'Content-Type: application/json' \
  -d '{"question":"What does Article 15 require?","k":3,"mode":"dense"}'
```

Only dense retrieval is currently supported. Optional Cohere reranking can be
enabled with `RERANKER_PROVIDER=cohere` and `COHERE_API_KEY` in `Backend/.env`.

## Useful checks

Run the frontend checks from `Frontend/ChatBot`:

```sh
npm run lint
npm run build
```

Run the retrieval benchmark from `Backend` after configuring Qdrant and Ollama:

```sh
source .venv/bin/activate
python eval.py
```
