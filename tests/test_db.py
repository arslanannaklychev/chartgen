import os

import pytest

from chartgen.config import load_db_settings
from chartgen.db import run_query

pytestmark = pytest.mark.skipif(
    not os.environ.get("CHARTGEN_APP_DB_PASSWORD"),
    reason="нужна база: задайте CHARTGEN_APP_DB_PASSWORD",
)


@pytest.fixture
def settings():
    return load_db_settings()

def test_select_returns_rows(settings):
    result = run_query("SELECT count(*) FROM synthetic.erp_products", settings)
    assert result.ok
    assert result.columns == ["count"]
    assert result.rows == [(17,)]


def test_write_is_blocked_by_read_only_transaction(settings):
    result = run_query("INSERT INTO synthetic.erp_products VALUES ('X', 'X', 'X')", settings)
    assert not result.ok
    assert result.error_kind == "sql"
    assert "read-only transaction" in result.error


def test_timeout_is_reported(settings):
    result = run_query("SELECT pg_sleep(2)", settings, timeout_ms=500)
    assert not result.ok
    assert result.error_kind == "timeout"


def test_rows_are_truncated(settings):
    result = run_query("SELECT * FROM synthetic.erp_sale_lines", settings, max_rows=10)
    assert result.ok
    assert len(result.rows) == 10
    assert result.truncated


def test_sql_error_is_returned_as_text(settings):
    result = run_query("SELECT no_such_column FROM synthetic.erp_products", settings)
    assert not result.ok
    assert result.error_kind == "sql"
    assert "does not exist" in result.error