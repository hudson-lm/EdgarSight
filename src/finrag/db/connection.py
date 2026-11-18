from __future__ import annotations

import psycopg

from finrag.config import get_settings


def connect(autocommit: bool = False) -> psycopg.Connection:
    return psycopg.connect(get_settings().database_url, autocommit=autocommit)