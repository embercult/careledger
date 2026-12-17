"""Runtime settings from the environment (and `.env` in development)."""
from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Settings:
    database_url: str
    data_dir: Path
    qr_secret: bytes
    session_secret: str
    seed_password: str


def _require(name: str) -> str:
    value = os.environ.get(name)
    if not value:
        raise RuntimeError(f"{name} is not set (see .env.example)")
    return value


def load_settings() -> Settings:
    from dotenv import load_dotenv

    load_dotenv(Path(".env"))
    return Settings(
        database_url=_require("DATABASE_URL"),
        data_dir=Path(os.environ.get("CARELEDGER_DATA_DIR", "var")),
        qr_secret=bytes.fromhex(_require("QR_SECRET")),
        session_secret=_require("SESSION_SECRET"),
        seed_password=_require("SEED_PASSWORD"),
    )
