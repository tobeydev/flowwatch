import os
from contextlib import contextmanager
from pathlib import Path

import psycopg
from psycopg.rows import dict_row
from dotenv import load_dotenv

# Load API-local env first (do not implicitly depend on repo-root .env).
API_ENV = Path(__file__).resolve().parents[1] / ".env"
if API_ENV.exists():
    load_dotenv(API_ENV)

DEFAULT_DATABASE_URL = "postgresql://postgres:testing@localhost:5434/envio-dev"


def get_database_url() -> str:
    return os.getenv("DATABASE_URL", DEFAULT_DATABASE_URL)


@contextmanager
def get_conn():
    conn = psycopg.connect(get_database_url(), row_factory=dict_row)
    try:
        yield conn
    finally:
        conn.close()
