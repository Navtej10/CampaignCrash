from contextlib import asynccontextmanager
import json
import os
import uuid

from fastapi import FastAPI, File, HTTPException, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, StreamingResponse

from app.config import (
    CAMPAIGNCRASH_MODEL,
    CORS_ORIGINS,
    DEV_LIGHT_MODE,
    GEMINI_RPD,
    GEMINI_RPM,
    GEMMA_MODEL,
    LLM_PROVIDER,
    MOCK_MODE,
)
from app.engine import (
    RateLimitExceeded,
    get_run,
    retest_campaign,
    retry_analysis_stream,
    run_crash_test,
    run_crash_test_stream,
)
from app.llm import extract_client_ip, get_governor, get_ip_limiter, get_llm_client
from app.llm.governor import next_pacific_midnight
from app.models import CampaignInput, CrashTestResult, CreativeReading, RetestRequest, RetestResult
from app.personas import DEFAULT_PERSONAS
from app.vision import understand_creative


@asynccontextmanager
async def lifespan(app: FastAPI):
    if not MOCK_MODE and LLM_PROVIDER == "gemini":
        client = get_llm_client()
        if client is not None:
            client.validate_startup()
    yield


app = FastAPI(title="CampaignCrash API", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=CORS_ORIGINS,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.exception_handler(RateLimitExceeded)
async def rate_limit_exception_handler(request: Request, exc: RateLimitExceeded):
    headers = {}
    if exc.retry_after_seconds is not None:
        headers["Retry-After"] = str(exc.retry_after_seconds)
    return JSONResponse(
        status_code=429,
        content={
            "detail": exc.message,
            "kind": exc.kind,
            "retry_after_seconds": exc.retry_after_seconds,
        },
        headers=headers,
    )


@app.get("/api/health")
def health():
    return {"status": "ok", "mock_mode": MOCK_MODE, "light_mode": DEV_LIGHT_MODE}


@app.get("/api/health/llm")
def health_llm():
    model = GEMMA_MODEL if LLM_PROVIDER == "gemini" else CAMPAIGNCRASH_MODEL
    if MOCK_MODE:
        return {
            "provider": LLM_PROVIDER,
            "model": model,
            "mock_mode": True,
            "remaining_requests_today": GEMINI_RPD,
            "daily_limit": GEMINI_RPD,
            "remaining_requests_this_minute": GEMINI_RPM,
            "breaker_state": "closed",
            "pacific_reset_time": next_pacific_midnight().isoformat(),
        }
    client = get_llm_client()
    info = client.health_info() if client is not None else {"provider": LLM_PROVIDER, "model": model}
    if LLM_PROVIDER != "gemini":
        gov = get_governor().health()
        info.setdefault("remaining_requests_today", gov["remaining_requests_today"])
        info.setdefault("daily_limit", gov["daily_limit"])
        info.setdefault("remaining_requests_this_minute", gov["remaining_requests_this_minute"])
        info.setdefault("breaker_state", gov["breaker_state"])
        info.setdefault("pacific_reset_time", gov["pacific_reset_time"])
    info["mock_mode"] = False
    return info


@app.get("/api/personas")
def list_personas():
    return DEFAULT_PERSONAS


@app.post("/api/creative-reading", response_model=CreativeReading | None)
def creative_reading_endpoint(campaign: CampaignInput):
    return understand_creative(campaign)


@app.post("/api/crash-test", response_model=CrashTestResult)
def crash_test(campaign: CampaignInput, request: Request):
    ip = extract_client_ip(request.headers, request.client.host if request.client else None)
    get_ip_limiter().check_and_record(ip)
    return run_crash_test(campaign)


def _sse_response(stream):
    async def sse_generator():
        try:
            async for event in stream:
                yield f"data: {json.dumps(event)}\n\n"
        except RateLimitExceeded as exc:
            yield f"data: {json.dumps({'type': 'stage_error', 'stage': 'stream', 'kind': 'rate_limit', 'retry_after_seconds': exc.retry_after_seconds, 'message': exc.message})}\n\n"
        except Exception as exc:
            yield f"data: {json.dumps({'type': 'error', 'message': str(exc)})}\n\n"

    return StreamingResponse(sse_generator(), media_type="text/event-stream")


@app.post("/api/crash-test/stream")
async def crash_test_stream(campaign: CampaignInput, request: Request):
    ip = extract_client_ip(request.headers, request.client.host if request.client else None)
    get_ip_limiter().check_and_record(ip)
    return _sse_response(run_crash_test_stream(campaign))


@app.post("/api/crash-test/{run_id}/retry-analysis")
async def crash_test_retry_analysis(run_id: str):
    if not get_run(run_id):
        raise HTTPException(status_code=404, detail=f"Run {run_id} not found or expired")
    return _sse_response(retry_analysis_stream(run_id))


@app.post("/api/crash-test/retest", response_model=RetestResult)
def crash_test_retest(payload: RetestRequest, request: Request):
    ip = extract_client_ip(request.headers, request.client.host if request.client else None)
    get_ip_limiter().check_and_record(ip)
    try:
        return retest_campaign(
            payload.run_id,
            payload.revised_input,
            include_stress_tests=payload.include_stress_tests,
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc))


@app.post("/api/campaigns/upload-video")
async def upload_video(file: UploadFile = File(...)):
    upload_id = str(uuid.uuid4())
    temp_dir = os.path.join(os.getcwd(), "temp_videos")
    os.makedirs(temp_dir, exist_ok=True)
    file_path = os.path.join(temp_dir, f"{upload_id}_{file.filename}")

    with open(file_path, "wb") as f:
        f.write(await file.read())

    return {"upload_id": upload_id}
