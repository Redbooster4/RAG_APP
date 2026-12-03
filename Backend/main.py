import os
import json
import logging

import httpx
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from starlette.concurrency import run_in_threadpool
from config import settings
from retrieval import retrieve
from prompts import GROUNDED_ANSWER_PROMPT

CHAT_WEBHOOK_URL = os.getenv("N8N_CHAT_WEBHOOK_URL", "")
FRONTEND_ORIGIN = os.getenv("FRONTEND_ORIGIN", "http://localhost:5173")
N8N_TIMEOUT_SECONDS = float(os.getenv("N8N_TIMEOUT_SECONDS", "120"))

app = FastAPI(title="PDF RAG Chatbot API")
app.add_middleware(
    CORSMiddleware,
    allow_origins=[FRONTEND_ORIGIN],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

class ChatRequest(BaseModel):
    question: str
    rerank: bool = True

class ChatResponse(BaseModel):
    interpreted_question: str
    detected_intent: str
    answer: str
    explanation: str
    applicable_rules: list
    supporting_clauses: list
    source_documents: list
    citations: list
    assumptions: list
    exceptions: list
    confidence: str
    requires_clarification: bool
    clarification_question: str


logger = logging.getLogger(__name__)

def normalize_answer(value: dict | str, question: str) -> dict:
    if isinstance(value, str):
        try:
            value = json.loads(value)
        except (ValueError, TypeError):
            value = {"answer": value}
    if isinstance(value, dict) and not isinstance(value.get("answer"), str):
        answer_alias = next(
            (value[key] for key in ("response", "output", "message", "reply")
             if isinstance(value.get(key), str)),
            None,
        )
        if answer_alias is not None:
            value = {**value, "answer": answer_alias}
    if isinstance(value, dict) and isinstance(value.get("answer"), str):
        try:
            parsed = json.loads(value["answer"])
            if isinstance(parsed, dict):
                value = {**value, **parsed}
        except (ValueError, TypeError):
            pass
    if not isinstance(value, dict):
        value = {}
    defaults = {
        "interpreted_question": question, "detected_intent": "unknown", "answer": "",
        "explanation": "", "applicable_rules": [], "supporting_clauses": [],
        "source_documents": [], "citations": [], "assumptions": [], "exceptions": [],
        "confidence": "unknown", "requires_clarification": False,
        "clarification_question": "",
    }
    return {key: value.get(key, default) for key, default in defaults.items()}

def require_webhook(url: str, name: str) -> str:
    if not url:
        raise HTTPException(status_code=503, detail=f"Set {name} to your n8n webhook URL.")
    return url


async def call_n8n(url: str, *, name: str, **request_args) -> httpx.Response:
    try:
        async with httpx.AsyncClient(timeout=N8N_TIMEOUT_SECONDS) as client:
            response = await client.post(url, **request_args)
    except httpx.TimeoutException as exc:
        raise HTTPException(status_code=504, detail=f"The n8n {name} workflow timed out.") from exc
    except httpx.RequestError as exc:
        raise HTTPException(status_code=502, detail=f"Could not reach the n8n {name} webhook.") from exc

    if not response.is_success:
        detail = response.text[:1000] or f"n8n returned HTTP {response.status_code}."
        raise HTTPException(status_code=502, detail=f"n8n {name} workflow failed: {detail}")
    return response


def response_object(response: httpx.Response, name: str) -> dict:
    try:
        body = response.json()
    except ValueError as exc:
        raise HTTPException(status_code=502, detail=f"The n8n {name} webhook must return a JSON object.") from exc
    if not isinstance(body, dict):
        raise HTTPException(status_code=502, detail=f"The n8n {name} webhook must return a JSON object.")
    return body


@app.get("/api/health")
async def health():
    return {"status": "ok"}


@app.get("/")
async def root():
    return {"name": app.title, "status": "ok", "retrieval_modes": ["dense"]}


class RetrieveRequest(BaseModel):
    question: str
    k: int = 5
    mode: str = "dense"
    rerank: bool = False


@app.post("/api/retrieve")
async def retrieve_api(request: RetrieveRequest):
    question = request.question.strip()
    if not question:
        raise HTTPException(status_code=400, detail="Question cannot be empty.")
    if not 1 <= request.k <= 100:
        raise HTTPException(status_code=400, detail="k must be between 1 and 100.")
    try:
        results = await run_in_threadpool(
            retrieve, question, mode=request.mode, k=request.k, use_reranker=request.rerank
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        logger.exception("Retrieval failed")
        raise HTTPException(status_code=503, detail="Retrieval is unavailable; check configuration and logs.") from exc
    return {"question": question, "mode": request.mode, "results": results}


@app.post("/api/chat", response_model=ChatResponse)
async def chat(request: ChatRequest):
    question = request.question.strip()
    if not question:
        raise HTTPException(status_code=400, detail="Question cannot be empty.")

    webhook_url = require_webhook(CHAT_WEBHOOK_URL, "N8N_CHAT_WEBHOOK_URL")
    use_reranker = request.rerank and settings.reranker_provider not in ("", "none", "off")
    try:
        passages = await run_in_threadpool(
            retrieve, question, mode="dense", use_reranker=use_reranker
        )
    except Exception as exc:
        logger.exception("Dense retrieval failed")
        raise HTTPException(status_code=503, detail="Document retrieval is unavailable.") from exc
    chat_payload = {
        "question": question,
        "chatInput": question,
        "repositoryEvidence": passages,
        "groundingInstructions": GROUNDED_ANSWER_PROMPT,
        "responseSchema": ["interpreted_question", "detected_intent", "answer", "explanation",
                           "applicable_rules", "supporting_clauses", "source_documents", "citations",
                           "assumptions", "exceptions", "confidence", "requires_clarification",
                           "clarification_question"],
    }
    response = await call_n8n(webhook_url, name="chat", json=chat_payload)
    body = response_object(response, "chat")
    
    structured = body.get("data") or body.get("output") or body
    normalized = normalize_answer(structured, question)
    if passages and not normalized["source_documents"]:
        normalized["source_documents"] = [
            {"document": item["document"], "source_id": item["id"], **item["source"]}
            for item in passages
        ]
    if passages and not normalized["supporting_clauses"]:
        normalized["supporting_clauses"] = [
            {"source_id": item["id"], "text": item["text"], **item["source"]} for item in passages
        ]
    if passages and not normalized["citations"]:
        normalized["citations"] = [
            " — ".join(part for part in (
                item["source"].get("file_name"),
                (f"page {item['source'].get('page_number')}" if item["source"].get("page_number") else None),
                (f"pages {item['source'].get('page_start')}–{item['source'].get('page_end')}"
                 if item["source"].get("page_start") and item["source"].get("page_end") else None),
                item["source"].get("section"),
            ) if part)
            for item in passages
        ]
    return ChatResponse(**normalized)
