# Compliance RAG backend

This repository contains the FastAPI adapter plus a dense Qdrant retrieval path. It
does not contain the hosted n8n workflow export or an endpoint for uploading files.
The `/api/chat` route continues to delegate answer generation to the configured n8n
webhook; the backend returns retrieved evidence alongside the normalized response.

## Architecture

- `main.py`: `/`, `/api/health`, `/api/retrieve`, and `/api/chat` endpoints.
- `retrieval.py` and `embeddings.py`: named-vector dense search with the configured
  Nomic/Ollama embedding model.
- `reranker.py`: optional Cohere reranking, disabled by default.
- `evaluation.py`, `eval.py`, `benchmark.json`: source-level and optional passage-level
  retrieval metrics and saved comparisons under `evaluation_results/`.
- `inspect_duplicates.py`: paginated duplicate audit, backup, and gated deletion.
- `ingestion.py`, `INGESTION_GUIDE.md`: deterministic chunk IDs and page-aware metadata
  primitives plus n8n implementation instructions.
- `prompts.py`: grounded generation instructions for use in the existing n8n LLM node.

## Setup

For the complete frontend and backend startup instructions, see the project
[README](../README.md). Use Python 3.11 or newer and install dependencies in the
active environment:

```sh
python -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

Create `Backend/.env` with the Qdrant, Ollama, and n8n chat settings described in the
project README. Do not commit it. Start the backend from this directory with
`uvicorn main:app --reload --host 127.0.0.1 --port 8000`.

The checked-in environment originally had `qdrant-client` 1.15.1 while the reported
server is 1.20.2. Qdrant recommends keeping client and server within one minor version;
the requirement now pins client 1.20.0. Install it in the intended interpreter and
verify with `python -c 'import sys, importlib.metadata as m; print(sys.executable, m.version("qdrant-client"))'`.
This environment could not reach package hosts during this audit, so the upgrade was
not installed or verified here.

## Retrieval modes

`POST /api/retrieve` accepts `{ "question": "...", "k": 5, "mode": "dense", "rerank": false }`.
It returns text, raw Qdrant similarity score, point ID, and available source metadata.
Scores are ranking signals, not accuracy percentages. `POST /api/chat` sends retrieved
passages to n8n and reranks them by default when a provider is configured. Send
`"rerank": false` to disable reranking for a chat request. `GET /` reports active modes.

Only dense retrieval is currently supported; requests for other modes are rejected.
Hybrid remains unavailable until the n8n sparse encoder and query-side equivalent are
identified and validated. Qdrant's named sparse vector and IDF modifier alone do not
define an encoder. The evaluator compares dense retrieval with and without optional
reranking. Reranking is configured with `RERANKER_PROVIDER=cohere` and `COHERE_API_KEY`;
it reranks dense candidates and does not change the stored vectors.

## Evaluation

Run `python eval.py` after configuring Qdrant and Ollama. Results are written as JSON
to `evaluation_results/`. Dense and dense-plus-reranking runs include direct,
paraphrased, clause, multi-document, and unsupported queries. Document metrics are based on expected filenames;
passage metrics require explicit passage IDs or page/section ground truth. Unsupported
question abstention cannot be evaluated by retrieval alone and is marked pending until
an answer-generation evaluator is configured. Hybrid comparisons are omitted until
sparse compatibility is established.

## Duplicate audit and cleanup safety

Run `python inspect_duplicates.py` to paginate all Qdrant points and create a JSON
report plus a full affected-point payload/vector backup under `qdrant_dedupe/`.
Only identical normalized text with known matching location metadata is considered
safe for proposed removal. Same text at different or missing locations is review-only.
Deletion is disabled unless `ENABLE_QDRANT_DEDUPE_DELETE=true`; inspect the report and
backup before a separate enabled run. No collection recreation is performed.

Actual page numbers must be emitted by page-aware PDF extraction. `loc.lines.from/to`
are not page numbers. For n8n updates, registry strategy and deployment ordering, see
[`INGESTION_GUIDE.md`](INGESTION_GUIDE.md). The hosted workflow was not accessible in
this repository, and no workflow JSON was modified or fabricated.

## Current audit limitations

The configured Qdrant host could not be resolved in the audit environment. Therefore
live payload shape, actual duplicate point IDs, vector schema, exact duplicate count,
and post-cleanup collection size remain unverified. The cleanup utility generates
those facts when run from a network-connected environment. No live points were changed.
