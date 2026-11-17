from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

import yaml
from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parents[2]

load_dotenv(PROJECT_ROOT / ".env")


@dataclass(frozen=True)
class Settings:
    sec_user_agent: str
    data_dir: Path
    database_url: str


@dataclass(frozen=True)
class Watchlist:
    tickers: list[str]
    forms: list[str]
    start_year: int


def get_settings() -> Settings:
    user_agent = os.getenv("SEC_USER_AGENT", "").strip()
    if "@" not in user_agent:
        raise RuntimeError(
            "SEC_USER_AGENT is missing in .env. "
            "The SEC requires a name and email, e.g. 'Hudson Chan hudson@example.com'."
        )

    data_dir = Path(os.getenv("DATA_DIR", str(PROJECT_ROOT / "data")))
    database_url = os.getenv(
        "DATABASE_URL", "postgresql://finrag:finrag@localhost:5432/finrag"
    )
    return Settings(user_agent, data_dir, database_url)


def load_watchlist(path: Path | None = None) -> Watchlist:
    path = path or PROJECT_ROOT / "config" / "watchlist.yaml"
    with open(path, encoding="utf-8") as f:
        raw = yaml.safe_load(f)

    return Watchlist(
        tickers=[t.upper() for t in raw["tickers"]],
        forms=list(raw.get("forms", ["10-K", "10-Q"])),
        start_year=int(raw.get("start_year", 2021)),
    )