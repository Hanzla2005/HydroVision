"""Application configuration loaded from environment variables and .env."""

from __future__ import annotations

import os
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent


def _load_env_file(path: Path) -> None:
    if not path.exists():
        return
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, val = line.split("=", 1)
        key = key.strip()
        val = val.strip().strip('"').strip("'")
        os.environ.setdefault(key, val)


_load_env_file(PROJECT_ROOT / ".env")
_load_env_file(PROJECT_ROOT / "backend" / ".env")


def _resolve_path(env_key: str, default_rel: str) -> Path:
    raw = os.getenv(env_key, default_rel)
    p = Path(raw)
    return p if p.is_absolute() else (PROJECT_ROOT / p).resolve()


class Settings:
    APP_NAME: str = "HydroVision"
    APP_VERSION: str = "2.0.0"
    TAGLINE: str = "Indus Basin Hydrological Monitoring & AI Forecasting Platform"

    ENV: str = os.getenv("FLOODLENS_ENV", "production" if os.getenv("VERCEL") else "development")
    IS_VERCEL: bool = bool(os.getenv("VERCEL"))
    HOST: str = os.getenv("FLOODLENS_HOST", "0.0.0.0")
    PORT: int = int(os.getenv("FLOODLENS_PORT", "8000"))
    LOG_LEVEL: str = os.getenv("FLOODLENS_LOG_LEVEL", "INFO").upper()

    CORS_ORIGINS: list[str] = [
        o.strip()
        for o in os.getenv(
            "FLOODLENS_CORS_ORIGINS",
            "http://localhost:5173,http://127.0.0.1:5173,http://localhost:4173,http://127.0.0.1:4173",
        ).split(",")
        if o.strip()
    ]
    MAX_MODEL_UPLOAD_MB: int = int(
        os.getenv("HYDROVISION_MAX_MODEL_MB", "4" if os.getenv("VERCEL") else "200")
    )

    HISTORICAL_DATA_DIR: Path = _resolve_path("FLOODLENS_HISTORICAL_DATA_DIR", "data/historical")
    EXPERIMENTS_DIR: Path = _resolve_path("HYDROVISION_EXPERIMENTS_DIR", "data/experiments")
    BUNDLED_MODELS_DIR: Path = _resolve_path("HYDROVISION_MODELS_DIR", "ml/attached_models")
    RUNTIME_MODELS_DIR: Path = (
        _resolve_path("HYDROVISION_RUNTIME_MODELS_DIR", "/tmp/hydrovision_models")
        if os.getenv("VERCEL")
        else BUNDLED_MODELS_DIR
    )
    BUNDLED_HISTORICAL_DB_PATH: Path = _resolve_path(
        "FLOODLENS_HISTORICAL_DB_PATH", "backend/storage/historical_hydro.db"
    )
    STORAGE_DIR: Path = (
        _resolve_path("FLOODLENS_STORAGE_DIR", "/tmp/hydrovision_storage")
        if os.getenv("VERCEL")
        else _resolve_path("FLOODLENS_STORAGE_DIR", "backend/storage")
    )

    GOOGLE_MAPS_API_KEY_CONFIGURED: bool = bool(
        os.getenv("VITE_GOOGLE_MAPS_API_KEY", "").strip()
        or os.getenv("GOOGLE_MAPS_API_KEY", "").strip()
    )


settings = Settings()
settings.STORAGE_DIR.mkdir(parents=True, exist_ok=True)
settings.RUNTIME_MODELS_DIR.mkdir(parents=True, exist_ok=True)
