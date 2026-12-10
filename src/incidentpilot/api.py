"""HTTP entry points for the local workbench and the original stateless API."""

import asyncio
import sqlite3
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated, Literal

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field
from starlette.concurrency import run_in_threadpool
from starlette.middleware.trustedhost import TrustedHostMiddleware

from . import __version__, assistant, store
from .boundary import RequestBoundary
from .investigation import MAX_LOG_BYTES, InvalidLog, LogTooLarge, analyze_log
from .models import InvestigationReport

WEB = Path(__file__).with_name("web")


@asynccontextmanager
async def lifespan(app):
    await run_in_threadpool(store.initialize)
    app.state.model_lock = asyncio.Lock()
    yield


app = FastAPI(
    docs_url=None,
    redoc_url=None,
    title="IncidentPilot",
    version=__version__,
    lifespan=lifespan,
    description="Local evidence-linked investigation workbench.",
)
app.add_middleware(RequestBoundary)
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1"])


def error_handler(status, message):
    async def handle(request, exc):
        return JSONResponse({"detail": message or str(exc)}, status)

    return handle


for exception, code, message in [
    (InvalidLog, 422, None),
    (LogTooLarge, 413, None),
    (store.CaseNotFound, 404, "Investigation not found."),
    (store.WorkspaceFull, 409, "Workspace contains 40 cases. Delete a case to import another."),
    (store.DecisionConflict, 409, "The replay decision is already final."),
    (assistant.ModelFailure, 502, None),
    (assistant.ProviderUnavailable, 503, "Configure a model in the server environment first."),
    (
        sqlite3.OperationalError,
        503,
        "Local storage is unavailable. Check disk space and permissions, then retry.",
    ),
]:
    app.add_exception_handler(exception, error_handler(code, message))


@app.get("/", include_in_schema=False)
def index():
    return FileResponse(WEB / "index.html")


@app.get("/docs", include_in_schema=False)
def docs():
    return FileResponse(WEB / "api-docs.html")


@app.get("/redoc", include_in_schema=False)
def redoc():
    return RedirectResponse("/docs")


app.mount("/assets", StaticFiles(directory=WEB), name="assets")


@app.get("/health")
def health():
    return {"status": "ok", "version": __version__}


async def read_report(file):
    try:
        data = await file.read(MAX_LOG_BYTES + 1)
        return await run_in_threadpool(analyze_log, data)
    finally:
        await file.close()


@app.post("/api/v1/incidents/analyze", response_model=InvestigationReport)
async def analyze(file: Annotated[UploadFile, File()]):
    return await read_report(file)


@app.get("/api/v1/workspace")
def workspace():
    config = assistant.configuration()
    return {
        "cases": store.list_cases(),
        "model": config[1] if config else None,
        "samples": [{"id": i, "title": item[0]} for i, item in store.SAMPLES.items()],
    }


@app.post("/api/v1/cases")
async def create_case(
    file: Annotated[UploadFile, File()], title: Annotated[str, Form(max_length=100)] = ""
):
    report = await read_report(file)
    name = title.strip() or "Uploaded investigation"
    if not name.isprintable():
        raise HTTPException(422, "Use a single-line case title.")
    return await run_in_threadpool(store.save, report, name, "upload")


@app.post("/api/v1/samples/{sample}")
def sample_case(sample: str):
    if sample not in store.SAMPLES:
        raise HTTPException(404, "Unknown sample.")
    title, filename = store.SAMPLES[sample]
    report = analyze_log((store.SAMPLE_DIR / filename).read_bytes())
    return store.save(report, title, "sample")


@app.get("/api/v1/cases/{case_id}")
def get_case(case_id: str):
    return store.get(case_id)


@app.delete("/api/v1/cases/{case_id}", status_code=204)
def delete_case(case_id: str):
    store.remove(case_id)
    return Response(status_code=204)


class Decision(BaseModel):
    outcome: Literal["approved", "rejected"]


@app.post("/api/v1/cases/{case_id}/decision")
def decide(case_id: str, decision: Decision):
    return store.decide(case_id, decision.outcome)


class AssistantRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    question: str = Field(default="", max_length=240)


@app.post("/api/v1/cases/{case_id}/assistant")
async def model_assessment(case_id: str, request: AssistantRequest | None = None):
    if app.state.model_lock.locked():
        raise HTTPException(429, "An assistant run is already in progress.")
    async with app.state.model_lock:
        case = await run_in_threadpool(store.get, case_id)
        result = await assistant.run(case, (request.question or None) if request else None)
        return await run_in_threadpool(store.save_ai, case_id, result, case["created"])
