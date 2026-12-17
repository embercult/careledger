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
    # WhatsApp (step 7, decision 069): the Meta app secret signs webhooks; the verify token answers Meta's challenge.
    whatsapp_app_secret: str | None = None
    whatsapp_verify_token: str | None = None


def _require(name: str) -> str:
    value = os.environ.get(name)
    if not value:
        raise RuntimeError(f"{name} is not set (see .env.example)")
    return value


def resolve_database_url() -> str:
    """DATABASE_URL from the environment or .env; the value `devdb` means the local pgserver."""
    from dotenv import load_dotenv

    load_dotenv(Path(".env"))
    url = _require("DATABASE_URL")
    if url == "devdb":  # local pgserver; its port is chosen at start, so resolve it now
        from careledger import devdb

        return devdb.database_url()
    return url


def load_settings() -> Settings:
    from dotenv import load_dotenv

    load_dotenv(Path(".env"))
    return Settings(
        database_url=resolve_database_url(),
        data_dir=Path(os.environ.get("CARELEDGER_DATA_DIR", "var")),
        qr_secret=bytes.fromhex(_require("QR_SECRET")),
        session_secret=_require("SESSION_SECRET"),
        seed_password=_require("SEED_PASSWORD"),
        whatsapp_app_secret=os.environ.get("WHATSAPP_APP_SECRET") or None,
        whatsapp_verify_token=os.environ.get("WHATSAPP_VERIFY_TOKEN") or None,
    )
