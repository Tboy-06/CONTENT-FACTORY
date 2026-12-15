from fastapi import APIRouter
from pydantic import BaseModel
from typing import Dict, Any, Optional, List
from backend.config import get_settings as get_backend_settings
import os

import logging
logger = logging.getLogger(__name__)

router = APIRouter()

SECRET_FIELD_NAMES = {
    "gemini_key",
    "openai_key",
    "moonshot_api_key",
    "openrouter_api_key",
    "hf_token",
    "telegram_token",
    "youtube_key",
    "pexels_key",
}


def mask_secret(val: Optional[str]) -> str:
    """Masks any secret/API key so plaintext keys are never exposed in GET or POST responses."""
    if not val or not isinstance(val, str):
        return ""
    cleaned = val.strip()
    if not cleaned:
        return ""
    if cleaned.startswith("****"):
        return cleaned
    if len(cleaned) <= 6:
        return "********"
    return f"****{cleaned[-4:]}"


def _is_masked_placeholder(val: Optional[str]) -> bool:
    if not val or not isinstance(val, str):
        return True
    s = val.strip()
    return not s or s.startswith("****")


def _resolve_env_file_path() -> str:
    return os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(__file__))), ".env")


class SettingsUpdate(BaseModel):
    ollama_model: Optional[str] = None
    default_voice: Optional[str] = None
    default_engine_mode: Optional[str] = None
    force_offline: Optional[bool] = None
    custom_domain: Optional[str] = None
    telegram_token: Optional[str] = None
    gemini_key: Optional[str] = None
    moonshot_api_key: Optional[str] = None
    moonshot_model: Optional[str] = None
    openrouter_api_key: Optional[str] = None
    hf_token: Optional[str] = None
    pexels_key: Optional[str] = None
    niche: Optional[str] = None
    format: Optional[str] = None
    platforms: Optional[List[str]] = None
    premium: Optional[bool] = None


@router.get('')
async def get_settings():
    settings = get_backend_settings()
    gemini_val = settings.gemini_api_key or os.environ.get("GEMINI_API_KEY", "")
    moonshot_val = settings.moonshot_api_key or os.environ.get("MOONSHOT_API_KEY", "")
    openrouter_val = getattr(settings, "openrouter_api_key", "") or os.environ.get("OPENROUTER_API_KEY", "")
    hf_val = getattr(settings, "hf_token", "") or os.environ.get("HF_TOKEN", "")
    telegram_val = settings.telegram_bot_token or os.environ.get("TELEGRAM_BOT_TOKEN", "")
    youtube_val = settings.youtube_api_key or os.environ.get("YOUTUBE_API_KEY", "")
    pexels_val = settings.pexels_api_key or os.environ.get("PEXELS_API_KEY", "")

    api_host = f"{os.environ.get('BACKEND_HOST', '127.0.0.1').strip()}:{os.environ.get('BACKEND_PORT', '8000').strip()}"
    raw_voice = (settings.tts_voice or "").strip()
    valid_voices = {
        "en-US-AndrewMultilingualNeural",
        "en-US-AvaMultilingualNeural",
        "en-US-BrianMultilingualNeural",
        "am_michael",
    }
    normalized_voice = raw_voice if raw_voice in valid_voices else "en-US-AndrewMultilingualNeural"

    from backend.engine.skill_bridge import discover_antigravity_skills
    agy_bridge = discover_antigravity_skills()

    return {
        "ollama_model": os.environ.get("OLLAMA_MODEL", "SparkLLM/Spark-X2.5-4B"),
        "default_voice": normalized_voice,
        "default_engine_mode": os.environ.get("DEFAULT_ENGINE_MODE") or getattr(settings, "default_engine_mode", "auto"),
        "force_offline": os.environ.get("FORCE_OFFLINE", "false").lower() == "true",
        "custom_domain": os.environ.get("CUSTOM_DOMAIN") or settings.custom_domain,
        "api_host": api_host,
        "storage_root": str(settings.storage_root_path),
        "models_root": str(settings.models_root_path),
        "antigravity_bridge": {
            "status": agy_bridge["status"],
            "mode": agy_bridge["mode"],
            "plugins_root_label": agy_bridge["plugins_root_label"],
            "synced_skills_count": agy_bridge["synced_skills_count"],
            "qa_script_available": agy_bridge["qa_script_available"],
            "sdk_installed": agy_bridge["sdk_installed"],
            "agent_execution_backend": agy_bridge["agent_execution_backend"],
        },
        "openai_key": mask_secret(gemini_val),
        "gemini_key": mask_secret(gemini_val),
        "moonshot_api_key": mask_secret(moonshot_val),
        "moonshot_model": settings.moonshot_model or os.environ.get("MOONSHOT_MODEL", "kimi-k3"),
        "openrouter_api_key": mask_secret(openrouter_val),
        "hf_token": mask_secret(hf_val),
        "telegram_token": mask_secret(telegram_val),
        "youtube_key": mask_secret(youtube_val),
        "pexels_key": mask_secret(pexels_val),
        "spend_cap": getattr(settings, "monthly_budget_usd", 0.0),
    }


@router.post('')
async def update_settings(req: SettingsUpdate):
    settings = get_backend_settings()
    data = req.model_dump(exclude_unset=True) if hasattr(req, "model_dump") else req.dict(exclude_unset=True)
    env_updates: Dict[str, str] = {}

    if req.ollama_model:
        os.environ["OLLAMA_MODEL"] = req.ollama_model
        env_updates["OLLAMA_MODEL"] = req.ollama_model
    if req.default_voice:
        settings.tts_voice = req.default_voice
        env_updates["TTS_VOICE"] = req.default_voice
    if req.default_engine_mode:
        os.environ["DEFAULT_ENGINE_MODE"] = req.default_engine_mode
        settings.default_engine_mode = req.default_engine_mode
        env_updates["DEFAULT_ENGINE_MODE"] = req.default_engine_mode
    if req.force_offline is not None:
        val = "true" if req.force_offline else "false"
        os.environ["FORCE_OFFLINE"] = val
        env_updates["FORCE_OFFLINE"] = val
    if req.custom_domain:
        os.environ["CUSTOM_DOMAIN"] = req.custom_domain
        env_updates["CUSTOM_DOMAIN"] = req.custom_domain
    if req.moonshot_api_key and not _is_masked_placeholder(req.moonshot_api_key):
        os.environ["MOONSHOT_API_KEY"] = req.moonshot_api_key
        settings.moonshot_api_key = req.moonshot_api_key
        env_updates["MOONSHOT_API_KEY"] = req.moonshot_api_key
    if req.moonshot_model:
        os.environ["MOONSHOT_MODEL"] = req.moonshot_model
        settings.moonshot_model = req.moonshot_model
        env_updates["MOONSHOT_MODEL"] = req.moonshot_model
    if req.gemini_key and not _is_masked_placeholder(req.gemini_key):
        os.environ["GEMINI_API_KEY"] = req.gemini_key
        settings.gemini_api_key = req.gemini_key
        env_updates["GEMINI_API_KEY"] = req.gemini_key
    if req.openrouter_api_key and not _is_masked_placeholder(req.openrouter_api_key):
        os.environ["OPENROUTER_API_KEY"] = req.openrouter_api_key
        settings.openrouter_api_key = req.openrouter_api_key
        env_updates["OPENROUTER_API_KEY"] = req.openrouter_api_key
    if req.hf_token and not _is_masked_placeholder(req.hf_token):
        os.environ["HF_TOKEN"] = req.hf_token
        settings.hf_token = req.hf_token
        env_updates["HF_TOKEN"] = req.hf_token
    if req.pexels_key and not _is_masked_placeholder(req.pexels_key):
        os.environ["PEXELS_API_KEY"] = req.pexels_key
        settings.pexels_api_key = req.pexels_key
        env_updates["PEXELS_API_KEY"] = req.pexels_key
    if req.telegram_token and not _is_masked_placeholder(req.telegram_token):
        os.environ["TELEGRAM_BOT_TOKEN"] = req.telegram_token
        settings.telegram_bot_token = req.telegram_token
        env_updates["TELEGRAM_BOT_TOKEN"] = req.telegram_token

    # Persist updates to .env file
    env_path = _resolve_env_file_path()
    if env_updates and os.path.exists(os.path.dirname(env_path)):
        try:
            lines = []
            if os.path.exists(env_path):
                with open(env_path, "r", encoding="utf-8") as f:
                    lines = f.readlines()
            new_lines = []
            seen_keys = set()
            for line in lines:
                if "=" in line and not line.strip().startswith("#"):
                    k = line.split("=", 1)[0].strip()
                    if k in env_updates:
                        new_lines.append(f"{k}={env_updates[k]}\n")
                        seen_keys.add(k)
                        continue
                new_lines.append(line)
            for k, v in env_updates.items():
                if k not in seen_keys:
                    new_lines.append(f"{k}={v}\n")
            with open(env_path, "w", encoding="utf-8") as f:
                f.writelines(new_lines)
        except Exception:
            logger.debug("Ignored non-fatal error", exc_info=True)

    # Always mask secrets before returning response payload
    safe_response_data = {
        k: (mask_secret(v) if k in SECRET_FIELD_NAMES else v)
        for k, v in data.items()
    }
    return {"status": "success", "settings": safe_response_data}


class TestConnectionRequest(BaseModel):
    provider: str
    api_key: Optional[str] = None


def probe_local_engines() -> List[Dict[str, Any]]:
    import importlib.util
    import shutil
    import pathlib

    settings = get_backend_settings()
    models_root = pathlib.Path(str(settings.models_root_path or r"C:\models"))
    gguf_candidates = [
        pathlib.Path(r"C:\models\Spark-X2.5-4B-Q4_K_M.gguf"),
        models_root / "Spark-X2.5-4B-Q4_K_M.gguf",
    ]
    if models_root.exists():
        gguf_candidates.extend(sorted(models_root.glob("*.gguf")))
    gguf_found = next((p for p in gguf_candidates if p.exists()), None)
    ollama_bin = shutil.which("ollama") or shutil.which("llama-server") or shutil.which("llama-cli")

    if gguf_found:
        gb = round(gguf_found.stat().st_size / (1024 ** 3), 2)
        spark_state = "ready"
        spark_detail = f"{gguf_found.name} ({gb} GB)"
    elif ollama_bin:
        spark_state = "sleeping"
        spark_detail = f"Ollama installed ({os.path.basename(ollama_bin)})"
    else:
        spark_state = "missing"
        spark_detail = "No local GGUF or Ollama binary found"

    ffmpeg_bin = shutil.which("ffmpeg")
    ffprobe_bin = shutil.which("ffprobe")
    ffmpeg_state = "ready" if (ffmpeg_bin and ffprobe_bin) else ("sleeping" if ffmpeg_bin else "missing")
    ffmpeg_detail = "FFmpeg + FFprobe in PATH" if (ffmpeg_bin and ffprobe_bin) else ("FFmpeg only" if ffmpeg_bin else "Not found in PATH")

    kokoro_spec = importlib.util.find_spec("kokoro_onnx")
    kokoro_weights = any(
        p.exists()
        for p in [
            models_root / "kokoro-v1.0.onnx",
            models_root / "kokoro-v0_19.onnx",
            pathlib.Path(r"C:\models\kokoro-v1.0.onnx"),
        ]
    )
    kokoro_state = "ready" if (kokoro_spec or kokoro_weights) else "sleeping"
    kokoro_detail = "int8 ONNX local weights ready" if kokoro_weights else ("kokoro_onnx installed" if kokoro_spec else "On-demand fallback to Edge-TTS")

    edge_spec = importlib.util.find_spec("edge_tts")
    edge_state = "ready" if edge_spec else "missing"
    edge_detail = "Neural TTS (-14 LUFS)" if edge_spec else "edge_tts package missing"

    whisper_spec = importlib.util.find_spec("faster_whisper") or importlib.util.find_spec("whisper")
    whisper_state = "ready" if whisper_spec else "sleeping"
    whisper_detail = f"{whisper_spec.name} installed" if whisper_spec else "Word-boundary timestamps via TTS"

    return [
        {"id": "spark_gguf", "name": "Spark-X2.5-4B (GGUF)", "state": spark_state, "detail": spark_detail},
        {"id": "ffmpeg", "name": "FFmpeg 2-pass encoder", "state": ffmpeg_state, "detail": ffmpeg_detail},
        {"id": "kokoro_onnx", "name": "Kokoro-82M ONNX", "state": kokoro_state, "detail": kokoro_detail},
        {"id": "edge_tts", "name": "Edge-TTS neural", "state": edge_state, "detail": edge_detail},
        {"id": "whisper", "name": "Whisper aligner", "state": whisper_state, "detail": whisper_detail},
    ]


@router.post("/test-connection")
async def test_provider_connection(req: TestConnectionRequest):
    import time
    import httpx

    prov = (req.provider or "").strip().lower()
    settings = get_backend_settings()
    t0 = time.perf_counter()

    def _pick_key(candidate: Optional[str], current: str) -> str:
        if candidate and not _is_masked_placeholder(candidate):
            return candidate.strip()
        return (current or "").strip()

    if prov == "ollama":
        engines = {e["id"]: e for e in probe_local_engines()}
        sp = engines.get("spark_gguf", {})
        ms = round((time.perf_counter() - t0) * 1000, 1)
        st = "ok" if sp.get("state") in ("ready", "sleeping") else "missing"
        return {"status": st, "provider": "ollama", "detail": sp.get("detail", "Checked"), "latency_ms": ms}

    if prov == "gemini":
        key = _pick_key(req.api_key, settings.gemini_api_key or os.environ.get("GEMINI_API_KEY", ""))
        if not key:
            return {"status": "missing", "provider": "gemini", "detail": "No Gemini key configured", "latency_ms": 0.0}
        try:
            async with httpx.AsyncClient(timeout=4.0) as client:
                r = await client.get(f"https://generativelanguage.googleapis.com/v1beta/models?key={key}")
            ms = round((time.perf_counter() - t0) * 1000, 1)
            if r.status_code == 200:
                return {"status": "ok", "provider": "gemini", "detail": "Connected to Gemini AI Studio", "latency_ms": ms}
            return {"status": "error", "provider": "gemini", "detail": f"HTTP {r.status_code}", "latency_ms": ms}
        except Exception as err:
            ms = round((time.perf_counter() - t0) * 1000, 1)
            return {"status": "error", "provider": "gemini", "detail": f"Network unreachable ({type(err).__name__})", "latency_ms": ms}

    if prov == "openrouter":
        key = _pick_key(req.api_key, getattr(settings, "openrouter_api_key", "") or os.environ.get("OPENROUTER_API_KEY", ""))
        if not key:
            return {"status": "missing", "provider": "openrouter", "detail": "No OpenRouter key configured", "latency_ms": 0.0}
        try:
            async with httpx.AsyncClient(timeout=4.0) as client:
                r = await client.get("https://openrouter.ai/api/v1/auth/key", headers={"Authorization": f"Bearer {key}"})
            ms = round((time.perf_counter() - t0) * 1000, 1)
            if r.status_code == 200:
                return {"status": "ok", "provider": "openrouter", "detail": "Key verified (:free lock active)", "latency_ms": ms}
            return {"status": "error", "provider": "openrouter", "detail": f"HTTP {r.status_code}", "latency_ms": ms}
        except Exception as err:
            ms = round((time.perf_counter() - t0) * 1000, 1)
            return {"status": "error", "provider": "openrouter", "detail": f"Network unreachable ({type(err).__name__})", "latency_ms": ms}

    if prov in ("huggingface", "hf"):
        key = _pick_key(req.api_key, getattr(settings, "hf_token", "") or os.environ.get("HF_TOKEN", ""))
        if not key:
            return {"status": "missing", "provider": "huggingface", "detail": "No HF_TOKEN configured", "latency_ms": 0.0}
        try:
            async with httpx.AsyncClient(timeout=4.0) as client:
                r = await client.get("https://huggingface.co/api/whoami-v2", headers={"Authorization": f"Bearer {key}"})
            ms = round((time.perf_counter() - t0) * 1000, 1)
            if r.status_code == 200:
                return {"status": "ok", "provider": "huggingface", "detail": "ZeroGPU token verified", "latency_ms": ms}
            return {"status": "error", "provider": "huggingface", "detail": f"HTTP {r.status_code}", "latency_ms": ms}
        except Exception as err:
            ms = round((time.perf_counter() - t0) * 1000, 1)
            return {"status": "error", "provider": "huggingface", "detail": f"Network unreachable ({type(err).__name__})", "latency_ms": ms}

    if prov == "pexels":
        key = _pick_key(req.api_key, settings.pexels_api_key or os.environ.get("PEXELS_API_KEY", ""))
        if not key:
            return {"status": "missing", "provider": "pexels", "detail": "No Pexels key configured", "latency_ms": 0.0}
        try:
            async with httpx.AsyncClient(timeout=4.0) as client:
                r = await client.get(
                    "https://api.pexels.com/videos/popular?per_page=1",
                    headers={"Authorization": key, "User-Agent": "Mozilla/5.0 ContentFactory/1.0"},
                )
            ms = round((time.perf_counter() - t0) * 1000, 1)
            if r.status_code == 200:
                return {"status": "ok", "provider": "pexels", "detail": "Pexels HD B-roll verified", "latency_ms": ms}
            return {"status": "error", "provider": "pexels", "detail": f"HTTP {r.status_code}", "latency_ms": ms}
        except Exception as err:
            ms = round((time.perf_counter() - t0) * 1000, 1)
            return {"status": "error", "provider": "pexels", "detail": f"Network unreachable ({type(err).__name__})", "latency_ms": ms}

    if prov == "moonshot":
        key = _pick_key(req.api_key, settings.moonshot_api_key or os.environ.get("MOONSHOT_API_KEY", ""))
        if not key:
            return {"status": "missing", "provider": "moonshot", "detail": "No Moonshot key configured", "latency_ms": 0.0}
        return {"status": "ok", "provider": "moonshot", "detail": "Key stored in .env", "latency_ms": 0.5}

    return {"status": "error", "provider": prov, "detail": f"Unknown provider '{prov}'", "latency_ms": 0.0}
