"""Offline tests: a fake client stands in for BigQuery."""
from types import SimpleNamespace

import pytest

from src.sql_guard import MAX_BYTES, UnsafeQueryError, run_safe_query


class FakeClient:
    def __init__(self, kind="SELECT", size=100, error=None):
        self.kind, self.size, self.error, self.calls = kind, size, error, []

    def query(self, sql, job_config, location):
        self.calls.append(job_config)
        if self.error:
            raise self.error
        return SimpleNamespace(statement_type=self.kind, total_bytes_processed=self.size,
                               result=lambda: ["row"])


@pytest.mark.parametrize("size", [0, 100, MAX_BYTES])
def test_allows_select_within_limit(size):
    client = FakeClient(size=size)
    assert run_safe_query(client, "SELECT 1") == ["row"]
    assert client.calls[0].dry_run is True
    assert client.calls[1].maximum_bytes_billed == MAX_BYTES


@pytest.mark.parametrize("client, sql", [
    (FakeClient(kind="DELETE"), "DELETE FROM t WHERE TRUE"),
    (FakeClient(kind="SCRIPT"), "SELECT 1; DROP TABLE t"),
    (FakeClient(size=MAX_BYTES + 1), "SELECT * FROM big"),
    (FakeClient(size=None), "SELECT 1"),
    (FakeClient(error=ValueError("syntax")), "SELEC 1"),
    (FakeClient(), "SELECT * FROM external_query('c', 'x')"),
    (FakeClient(), "   "),
])
def test_blocks_unsafe(client, sql):
    with pytest.raises(UnsafeQueryError):
        run_safe_query(client, sql)
    assert len(client.calls) <= 1  # never got past the dry run