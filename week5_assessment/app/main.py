import json
import logging
import time
import uuid
from collections import defaultdict, deque
from datetime import datetime, timezone
from typing import AsyncIterator

from fastapi import FastAPI, Depends, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse, JSONResponse
from pydantic import BaseModel
from app.config import Settings, get_settings
from app.schemas import SessionCreate, ChatRequest
from app.security import verify_api_key
from app.store import ChatStore
from app.providers import LLMService, ProviderError
from app.token_utils import count_tokens, trim_history
from app.costs import estimate_cost
from app.memory import Conversation

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
logger = logging.getLogger("company_chat")
store = ChatStore()
request_events = defaultdict(deque)

def get_store() -> ChatStore:
    return store

def get_llm_client(settings: Settings = Depends(get_settings)) -> LLMService:
    return LLMService(settings)

app = FastAPI(title="Company LLM Chat Service", version="1.0.0")
app.add_middleware(CORSMiddleware,
    allow_origins=[x.strip() for x in get_settings().cors_origins.split(",") if x.strip()],
    allow_credentials=False, allow_methods=["GET","POST","DELETE","OPTIONS"],
    allow_headers=["Content-Type","x-api-key","X-Request-ID"])

@app.middleware("http")
async def add_request_id(request: Request, call_next):
    request_id = request.headers.get("X-Request-ID", str(uuid.uuid4()))
    request.state.request_id = request_id
    started = time.perf_counter()
    response = await call_next(request)
    response.headers["X-Request-ID"] = request_id
    logger.info("request_id=%s method=%s path=%s status=%s duration_ms=%.2f",
                request_id, request.method, request.url.path, response.status_code,
                (time.perf_counter()-started)*1000)
    return response

@app.exception_handler(HTTPException)
async def http_exception_handler(request: Request, exc: HTTPException):
    labels = {401:"authentication_error",403:"authentication_error",404:"not_found",
              413:"payload_too_large",429:"rate_limit",502:"upstream_error"}
    return JSONResponse(status_code=exc.status_code,
        content={"error":labels.get(exc.status_code,"request_error"),
                 "detail":exc.detail,"request_id":getattr(request.state,"request_id","unknown")},
        headers=exc.headers)

def enforce_rate_limit(key_hash: str, limit: int = 100):
    now = time.time()
    events = request_events[key_hash]
    while events and now - events[0] > 86400:
        events.popleft()
    if len(events) >= limit:
        raise HTTPException(status_code=429, detail="Daily request limit exceeded.",
                            headers={"Retry-After":"3600"})
    events.append(now)

@app.get("/health")
async def health():
    return {"status":"ok","service":"company-llm-chat"}

@app.post("/sessions")
async def create_session(payload: SessionCreate,
                         key_hash: str = Depends(verify_api_key),
                         db: ChatStore = Depends(get_store)):
    enforce_rate_limit(key_hash, get_settings().max_requests_per_day)
    return db.create_session(key_hash, payload.title)

@app.get("/sessions/{session_id}/messages")
async def get_messages(session_id: str, key_hash: str = Depends(verify_api_key),
                       db: ChatStore = Depends(get_store)):
    if not db.get_session(session_id, key_hash):
        raise HTTPException(404, "Session not found.")
    return {"session_id":session_id,"messages":db.get_messages(session_id)}

@app.delete("/sessions/{session_id}")
async def delete_session(session_id: str, key_hash: str = Depends(verify_api_key),
                         db: ChatStore = Depends(get_store)):
    if not db.get_session(session_id, key_hash):
        raise HTTPException(404, "Session not found.")
    db.delete_session(session_id)
    return {"detail":"Session deleted."}

@app.get("/usage")
async def usage(key_hash: str = Depends(verify_api_key), db: ChatStore = Depends(get_store)):
    return db.daily_usage(key_hash)

@app.post("/chat/stream")
async def chat_stream(payload: ChatRequest, key_hash: str = Depends(verify_api_key),
                      llm: LLMService = Depends(get_llm_client),
                      db: ChatStore = Depends(get_store),
                      settings: Settings = Depends(get_settings)):
    enforce_rate_limit(key_hash, settings.max_requests_per_day)
    messages = [{"role":"user","content":payload.message}]
    if count_tokens(messages) > settings.max_input_tokens:
        raise HTTPException(413, "Input exceeds the configured token limit.")
    async def events() -> AsyncIterator[str]:
        started = time.perf_counter()
        first_token = None
        answer_parts = []
        try:
            async for part in llm.stream_gemini(messages):
                if first_token is None:
                    first_token = time.perf_counter()
                answer_parts.append(part)
                yield f"data: {json.dumps({'type':'token','text':part})}\n\n"
            answer = "".join(answer_parts)
            out_tokens = count_tokens([{"role":"assistant","content":answer}])
            in_tokens = count_tokens(messages)
            cost = estimate_cost(in_tokens,out_tokens,settings.input_cost_per_million,settings.output_cost_per_million)
            db.log_usage(key_hash, "stream", settings.gemini_model, in_tokens, out_tokens, cost)
            yield f"data: {json.dumps({'type':'done','input_tokens':in_tokens,'output_tokens':out_tokens,'first_token_seconds':round((first_token-started),3) if first_token else None})}\n\n"
        except Exception:
            logger.exception("Streaming provider failed")
            yield f"data: {json.dumps({'type':'error','detail':'The AI provider is temporarily unavailable.'})}\n\n"
    return StreamingResponse(events(), media_type="text/event-stream",
                             headers={"Cache-Control":"no-cache","X-Accel-Buffering":"no"})

@app.post("/sessions/{session_id}/chat")
async def chat(session_id: str, payload: ChatRequest,
               key_hash: str = Depends(verify_api_key),
               db: ChatStore = Depends(get_store),
               llm: LLMService = Depends(get_llm_client),
               settings: Settings = Depends(get_settings)):
    enforce_rate_limit(key_hash, settings.max_requests_per_day)
    session = db.get_session(session_id,key_hash)
    if not session:
        raise HTTPException(404,"Session not found.")
    history = db.get_messages(session_id)
    conversation = Conversation()
    for item in history:
        conversation.add(item["role"],item["content"])
    conversation.add("user",payload.message)
    context = conversation.build_context(settings.history_token_budget,settings.system_token_budget)
    input_tokens = count_tokens(context)
    if input_tokens > settings.max_input_tokens:
        raise HTTPException(413,"Conversation exceeds the configured input token limit.")
    db.add_message(session_id,"user",payload.message,count_tokens([{"role":"user","content":payload.message}]))
    try:
        answer, model, provider_input, provider_output = await llm.ask_gemini(context)
    except ProviderError as exc:
        raise HTTPException(502,str(exc))
    except Exception:
        logger.exception("LLM request failed")
        raise HTTPException(502,"The AI provider is temporarily unavailable.")
    output_tokens = provider_output or count_tokens([{"role":"assistant","content":answer}])
    input_tokens = provider_input or input_tokens
    cost = estimate_cost(input_tokens,output_tokens,settings.input_cost_per_million,settings.output_cost_per_million)
    db.add_message(session_id,"assistant",answer,output_tokens)
    db.log_usage(key_hash,session_id,model,input_tokens,output_tokens,cost)
    return {"session_id":session_id,"answer":answer,"model":model,
            "input_tokens":input_tokens,"output_tokens":output_tokens,
            "estimated_cost_usd":cost}
