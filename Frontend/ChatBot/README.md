# Compliance Document Check

A React frontend for reviewing compliance documents. Ask about obligations, controls, exceptions, and potential gaps, then review answers alongside supporting clauses and citations when supplied by the backend.

## Run locally

```sh
npm ci
npm run dev
```

The Vite development server proxies `/api` requests to `http://127.0.0.1:8000` by
default. Start the FastAPI backend first; no frontend environment file is required
for the default setup. Set `VITE_BACKEND_ORIGIN` in `.env.local` if the backend
runs elsewhere. See the [project README](../../README.md) for full setup, backend
configuration, and run instructions.

The backend retrieves relevant document evidence and sends grounded compliance questions to the configured workflow. Set `N8N_CHAT_WEBHOOK_URL` in `Backend/.env` for review responses.

## Build

```sh
npm run build
npm run lint
```
