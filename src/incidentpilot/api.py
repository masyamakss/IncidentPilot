"""A small FastAPI boundary; log bytes never become paths, commands, or prompts."""

from fastapi import FastAPI, File, HTTPException, UploadFile

from . import __version__
from .investigation import MAX_LOG_BYTES, InvalidLog, LogTooLarge, analyze_log
from .models import InvestigationReport

app = FastAPI(
    title="IncidentPilot",
    version=__version__,
    description="Evidence-first deterministic incident diagnostics (no LLM yet).",
)


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok", "version": __version__}


@app.post("/api/v1/incidents/analyze", response_model=InvestigationReport)
async def analyze(file: UploadFile = File(...)) -> InvestigationReport:
    # The filename is deliberately NOT used as a filesystem path.
    try:
        content = await file.read(MAX_LOG_BYTES + 1)
        if len(content) > MAX_LOG_BYTES:
            raise HTTPException(status_code=413, detail="log file exceeds 1 MiB")
        return analyze_log(content)
    except LogTooLarge as exc:
        raise HTTPException(status_code=413, detail=str(exc)) from exc
    except InvalidLog as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    finally:
        await file.close()
