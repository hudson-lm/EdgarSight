"""
To run: python -m finrag.db.migrate
"""
from __future__ import annotations

import logging

from finrag.config import PROJECT_ROOT
from finrag.db.connection import connect

log = logging.getLogger(__name__)

SCHEMA_FILE = PROJECT_ROOT / "db" / "schema.sql"


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")

    sql = SCHEMA_FILE.read_text(encoding="utf-8")
    with connect() as conn:
        conn.execute(sql)
    log.info("Schema applied from %s", SCHEMA_FILE)


if __name__ == "__main__":
    main()