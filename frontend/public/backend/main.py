import os
import json
import tempfile
import shutil
from typing import Optional
from fastapi import FastAPI, UploadFile, File, Form, HTTPException, Request
from fastapi.responses import StreamingResponse
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from pathlib import Path
import sys
from pathlib import Path
sdk_path = Path(__file__).resolve().parent.parent / "trace-engine-core"
if sdk_path.exists():
    sys.path.insert(0, str(sdk_path))
else:
    sys.path.insert(0, "/app/trace-engine-core")

import trace
from agent import run_resume_search_agent
from ingest import batch_ingest, process_and_ingest
from security import (
    ValidationError,
    safe_filename,
    safe_join,
    is_allowed_upload,
    enforce_upload_limits,
    safe_error_detail,
    validate_vllm_url,
    MAX_ARCHIVE_MEMBERS,
)

app = FastAPI(title="TRACE Resume Search")

# CORS: do NOT use "*" together with credentials (browsers reject it and it is an
# anti-pattern). Origins are an explicit, env-driven allow-list. Set
# TRACE_ALLOWED_ORIGINS to a comma-separated list for production; default is the
# local dev origin only.
_origins = [
    o.strip()
    for o in os.getenv(
        "TRACE_ALLOWED_ORIGINS", "http://localhost:8000,http://127.0.0.1:8000"
    ).split(",")
    if o.strip()
]
app.add_middleware(
    CORSMiddleware,
    allow_origins=_origins,
    allow_credentials=False,
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type"],
)

INDEX_DIR = os.getenv("TRACE_INDEX_DIR", os.path.expanduser("~/.trace/idx"))
DOCUMENTS_DIR = os.path.join(INDEX_DIR, "documents")
os.makedirs(DOCUMENTS_DIR, exist_ok=True)

SETTINGS_FILE = os.path.join(INDEX_DIR, "settings.json")

def load_settings():
    is_in_docker = os.path.exists("/.dockerenv") or os.getenv("IS_IN_DOCKER") == "1"
    default_vllm_url = "http://vllm:8000/v1" if is_in_docker else "http://localhost:8001/v1"
    
    default_settings = {
        "backend": "gemini",
        "vllm_url": default_vllm_url,
        "vllm_model": "qwen2.5:3b"
    }
    
    if os.path.exists(SETTINGS_FILE):
        try:
            with open(SETTINGS_FILE, "r") as f:
                data = json.load(f)
                # merge with defaults in case of missing keys
                return {**default_settings, **data}
        except Exception:
            pass
    return default_settings

def save_settings(settings):
    try:
        with open(SETTINGS_FILE, "w") as f:
            json.dump(settings, f, indent=2)
    except Exception as e:
        print(f"Failed to save settings: {e}")

from pydantic import BaseModel

class SettingsPayload(BaseModel):
    backend: str
    vllm_url: Optional[str] = None
    vllm_model: Optional[str] = None

class TestVllmPayload(BaseModel):
    vllm_url: str
    vllm_model: str

@app.get("/api/settings")
async def get_settings():
    return load_settings()

@app.post("/api/settings")
async def update_settings(payload: SettingsPayload):
    if payload.backend not in ["gemini", "vllm"]:
        raise HTTPException(status_code=400, detail="Invalid backend. Must be 'gemini' or 'vllm'.")
    
    settings = load_settings()
    settings["backend"] = payload.backend
    if payload.vllm_url is not None:
        # SSRF guard: the URL is later used as an OpenAI base_url that the agent
        # ships resume PII to. Only persist hosts on the allow-list.
        try:
            settings["vllm_url"] = validate_vllm_url(payload.vllm_url)
        except ValidationError as ve:
            raise HTTPException(status_code=400, detail=str(ve))
    if payload.vllm_model is not None:
        settings["vllm_model"] = payload.vllm_model

    save_settings(settings)
    return {"status": "success", "settings": settings}

@app.post("/api/settings/test-vllm")
async def test_vllm_connection(payload: TestVllmPayload):
    from openai import OpenAI
    # SSRF guard before we make any outbound connection (this endpoint is an
    # unauthenticated "connect to a URL I give you" primitive otherwise).
    try:
        target_url = validate_vllm_url(payload.vllm_url)
    except ValidationError as ve:
        raise HTTPException(status_code=400, detail=str(ve))
    try:
        client = OpenAI(base_url=target_url, api_key="EMPTY", timeout=5.0)
        models = client.models.list()
        available_models = [m.id for m in models.data]
        if payload.vllm_model not in available_models:
            return {
                "status": "warning",
                "message": f"Connected, but model '{payload.vllm_model}' not found. Available models: {', '.join(available_models)}"
            }
        return {"status": "success", "message": "Successfully connected to vLLM and verified model!"}
    except HTTPException:
        raise
    except Exception as e:
        # Don't echo raw connection errors (they leak internal host/port details).
        return {"status": "error", "message": safe_error_detail(e, public_message="Connection failed.")}


@app.post("/api/upload/batch")
async def upload_batch(request: Request):
    """Uploads multiple resumes or ZIP archives and ingests them recursively into TRACE."""
    try:
        form = await request.form(max_files=10000, max_fields=10000)
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))
        
    files = form.getlist("files")
    if len(files) > MAX_ARCHIVE_MEMBERS:
        raise HTTPException(
            status_code=400,
            detail=f"Exceeded maximum upload limit of {MAX_ARCHIVE_MEMBERS} files.",
        )

    total_chunks = 0
    files_processed = 0

    import asyncio

    def process_all():
        nonlocal total_chunks, files_processed
        with trace.TraceIndex(INDEX_DIR, families=["text_semantic"], require_license=False) as idx:
            for file in files:
                # SECURITY: never trust file.filename. Sanitize to a bare basename
                # and reject unsupported extensions *before* touching the disk, so
                # a name like "../../app/backend/agent.py" cannot escape temp_dir
                # (which, with uvicorn --reload, would be remote code execution).
                clean_name = safe_filename(getattr(file, "filename", None))
                if not is_allowed_upload(clean_name):
                    raise ValidationError(
                        f"Unsupported file type for '{clean_name}'. "
                        "Allowed: PDF, DOCX, TXT, ZIP."
                    )

                file_bytes = file.file.read()
                enforce_upload_limits(len(file_bytes), filename=clean_name)

                temp_dir = tempfile.mkdtemp()
                # safe_join guarantees the write stays inside temp_dir.
                temp_path = safe_join(temp_dir, clean_name)
                with open(temp_path, "wb") as temp_file:
                    temp_file.write(file_bytes)

                try:
                    from ingest import process_file_or_zip
                    chunks = process_file_or_zip(temp_path, idx)
                    total_chunks += chunks
                    files_processed += 1
                finally:
                    shutil.rmtree(temp_dir, ignore_errors=True)

    try:
        await asyncio.to_thread(process_all)
    except (ValueError, ValidationError) as ve:
        # ValidationError subclasses ValueError; both are client-fixable -> 400.
        raise HTTPException(status_code=400, detail=str(ve))
    except Exception as e:
        # Do not leak internal exception text (paths, versions) to the client.
        raise HTTPException(
            status_code=500,
            detail=safe_error_detail(e, public_message="Ingestion failed."),
        )

    return {"status": "success", "files_processed": files_processed, "chunks_ingested": total_chunks}

@app.get("/api/search/stream")
async def search_stream(query: str):
    """Streams the LLM agent's thought process as it searches the TRACE engine."""
    query = (query or "").strip()
    if not query:
        raise HTTPException(status_code=400, detail="Query must not be empty.")
    # Bound the query: a giant query is both a token-cost DoS and a larger
    # direct-prompt-injection surface against the agent.
    if len(query) > 2000:
        raise HTTPException(status_code=400, detail="Query exceeds 2000 characters.")
    
    settings = load_settings()
    # Defense-in-depth: re-validate the persisted URL before the agent connects,
    # in case settings.json was modified outside the validated API path.
    if settings.get("backend") == "vllm":
        try:
            validate_vllm_url(settings.get("vllm_url", ""))
        except ValidationError as ve:
            raise HTTPException(status_code=400, detail=str(ve))
    return StreamingResponse(
        run_resume_search_agent(
            user_query=query,
            backend_name=settings["backend"],
            vllm_url=settings["vllm_url"],
            vllm_model=settings["vllm_model"]
        ),
        media_type="text/event-stream"
    )


# Mount static documents folder
app.mount("/documents", StaticFiles(directory=DOCUMENTS_DIR), name="documents")

# Mount React Frontend if it exists
static_dir = Path("../frontend/dist")
if static_dir.exists():
    app.mount("/", StaticFiles(directory=str(static_dir), html=True), name="static")

if __name__ == "__main__":
    import uvicorn
    # SECURITY: never run with reload=True in production — the reloader watches the
    # source tree and re-executes it on change, turning any file write into code
    # execution. Gate it behind an explicit opt-in env var for local dev only.
    dev_reload = os.getenv("TRACE_DEV_RELOAD", "0") == "1"
    uvicorn.run("main:app", host=os.getenv("TRACE_BIND_HOST", "127.0.0.1"),
                port=int(os.getenv("TRACE_PORT", "8000")), reload=dev_reload)
