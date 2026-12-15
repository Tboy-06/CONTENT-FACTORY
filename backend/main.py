from __future__ import annotations

import asyncio
import contextlib
import logging
import sys
from typing import AsyncGenerator

if sys.platform == "win32":
    asyncio.set_event_loop_policy(asyncio.WindowsProactorEventLoopPolicy())

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
import os

from backend.config import get_settings
from backend.scheduler import init_scheduler, shutdown_scheduler
from backend.telegram_bot import start_bot, stop_bot
from backend.api.copilot import router as copilot_router
from backend.api.jobs import router as jobs_router, get_cache_status, clear_cache
from backend.api.workflow import router as workflow_router
from backend.api.settings import router as settings_router
from backend import log_redact

settings = get_settings()

logging.basicConfig(
    level=getattr(logging, settings.log_level.upper(), logging.INFO),
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    handlers=[log_redact.install(logging.StreamHandler(sys.stdout))],
)

logger = logging.getLogger(__name__)


@contextlib.asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    logger.info("Starting CONTENT-FACTORY backend...")

    # AC Power-Outage Fail-Safe Boot Check & Interrupted Job Auto-Resume
    try:
        from backend.engine.failsafe import run_startup_failsafe_recovery
        fs_report = await run_startup_failsafe_recovery()
        logger.info(
            f"[FailSafe] AC-Direct protection active (resumed_jobs={fs_report.get('resumed_jobs')}, "
            f"repaired_files={len(fs_report.get('repaired_files', []))})"
        )
    except Exception as fs_err:
        logger.warning(f"[FailSafe] Startup recovery warning: {fs_err}")

    # Initialize scheduler
    await init_scheduler()

    # Start Telegram bot
    if settings.telegram_bot_token:
        try:
            await start_bot()
        except Exception as e:
            logger.error(f"Failed to start bot: {e}")

    logger.info("CONTENT-FACTORY backend started successfully")
    yield

    logger.info("Shutting down CONTENT-FACTORY backend...")
    await shutdown_scheduler()
    if settings.telegram_bot_token:
        try:
            await stop_bot()
        except Exception as e:
            logger.error(f"Failed to stop bot: {e}")
    try:
        from backend.engine.brain import shutdown_local_brain
        shutdown_local_brain()
    except Exception as e:
        logger.error(f"Failed to stop local brain subprocess: {e}")
    logger.info("CONTENT-FACTORY backend stopped")


app = FastAPI(
    title="CONTENT-FACTORY",
    description="Multi-agent AI content automation pipeline",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(copilot_router, prefix="/api/copilot", tags=["copilot"])
app.include_router(jobs_router, prefix="/api/jobs", tags=["jobs"])
app.include_router(workflow_router, prefix="/api/workflow", tags=["workflow"])
app.include_router(settings_router, prefix="/api/settings", tags=["settings"])

app.add_api_route("/api/system/cache", get_cache_status, methods=["GET"], tags=["system"])
app.add_api_route("/api/system/cache/clear", clear_cache, methods=["POST"], tags=["system"])


@app.get("/api/system/failsafe", tags=["system"])
async def get_system_failsafe_status() -> JSONResponse:
    from backend.engine.failsafe import get_failsafe_status
    return JSONResponse(get_failsafe_status())


@app.get("/api/system/local-engines", tags=["system"])
async def get_local_engines_status() -> JSONResponse:
    from backend.api.settings import probe_local_engines
    return JSONResponse({"status": "ok", "engines": probe_local_engines()})

import shutil

JOBS_SCRATCH_ROOT = settings.jobs_scratch_dir
OUTPUT_ROOT = str(settings.output_dir)
TEMP_ROOT = str(settings.temp_dir)
os.makedirs(OUTPUT_ROOT, exist_ok=True)
os.makedirs(TEMP_ROOT, exist_ok=True)
os.makedirs(JOBS_SCRATCH_ROOT, exist_ok=True)

# Migrate any legacy local jobs/<id> folders into configured scratch storage
legacy_jobs_dir = str(settings.output_dir.parent / "jobs")
if os.path.exists(legacy_jobs_dir):
    try:
        for entry in os.listdir(legacy_jobs_dir):
            src_j = os.path.join(legacy_jobs_dir, entry)
            dst_j = os.path.join(JOBS_SCRATCH_ROOT, entry)
            if os.path.isdir(src_j):
                if not os.path.exists(dst_j):
                    shutil.move(src_j, dst_j)
                else:
                    shutil.copytree(src_j, dst_j, dirs_exist_ok=True)
                    shutil.rmtree(src_j, ignore_errors=True)
    except Exception as _mig_err:
        logger.warning(f"Could not migrate legacy jobs folder: {_mig_err}")

app.mount("/output", StaticFiles(directory=OUTPUT_ROOT), name="output")
app.mount("/temp", StaticFiles(directory=TEMP_ROOT), name="temp")
app.mount("/jobs", StaticFiles(directory=JOBS_SCRATCH_ROOT), name="jobs")

@app.get("/health")
async def health_check() -> JSONResponse:
    return JSONResponse({"status": "ok", "service": "content-factory"})

@app.get("/v1/models")
async def list_models() -> JSONResponse:
    return JSONResponse({
        "object": "list",
        "data": [
            {"id": "models/gemini-3.8-flash", "object": "model", "owned_by": "google"},
            {"id": "models/gemini-3.6-flash", "object": "model", "owned_by": "google"},
            {"id": "models/gemini-3.5-flash-lite", "object": "model", "owned_by": "google"},
            {"id": "spark-x2.5-4b", "object": "model", "owned_by": "local"}
        ]
    })

@app.get("/api/health")
async def api_health_check() -> JSONResponse:
    return JSONResponse({"status": "ok"})

@app.get("/api/capabilities")
async def get_capabilities() -> JSONResponse:
    return JSONResponse([
        {"stage": "Research", "offline": "Cached Vault Dossier", "free": "Wikipedia + Wikimedia REST ($0)", "premium": "Locked Off ($0 Rule)"},
        {"stage": "Script & Style", "offline": f"Local {settings.ollama_model}", "free": "Antigravity Mode 3 + Gemini / OpenRouter :free", "premium": "Locked Off ($0 Rule)"},
        {"stage": "Visuals (U1-U8)", "offline": "Pillow Forensic & U4 2D Canvas", "free": "Pexels HD + Flux + LTX-2.5 ZeroGPU", "premium": "Locked Off ($0 Rule)"},
        {"stage": "Voice & Subs", "offline": "Kokoro-82M int8 ONNX", "free": "Edge-TTS Neural + Semantic Single-Line ASS", "premium": "Locked Off ($0 Rule)"},
        {"stage": "Render & QA", "offline": "2-Pass FFmpeg (-threads 4)", "free": "Top-72% Freeze QA + 5-Part Publishing Kit", "premium": "Locked Off ($0 Rule)"}
    ])


@app.get("/")
async def root() -> JSONResponse:
    return JSONResponse(
        {
            "service": "CONTENT-FACTORY",
            "version": "1.0.0",
            "status": "running",
            "docs": "/docs",
        }
    )


if __name__ == "__main__":
    import uvicorn
    api_host = os.environ.get("BACKEND_HOST", "127.0.0.1")
    api_port = int(os.environ.get("BACKEND_PORT", "8000"))
    uvicorn.run("backend.main:app", host=api_host, port=api_port, reload=True)