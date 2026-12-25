"""Shared test setup."""
import pytest

from src import config


@pytest.fixture
def test_conn():
    """A connection that works in a temporary schema, never on the real tables."""
    if not (config.ROOT / ".env").exists():
        pytest.skip("no .env: run scripts/setup_db.py")
    with config.connect() as conn:
        conn.autocommit = True
        conn.execute("DROP SCHEMA IF EXISTS test_pipeline CASCADE")
        conn.execute("CREATE SCHEMA test_pipeline")
        conn.execute("SET search_path TO test_pipeline")
        yield conn
        conn.execute("DROP SCHEMA test_pipeline CASCADE")
