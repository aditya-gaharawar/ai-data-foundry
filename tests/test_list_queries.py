from unittest.mock import Mock

import pytest
from foundry import api
from sqlalchemy import create_engine, event
from sqlalchemy.orm import Session


@pytest.mark.parametrize("size", [0, 2, 100])
def test_page_enrichment_is_batched_and_tenant_scoped(monkeypatch, size):
    principal = Mock(organization_id="org")
    engine = create_engine("sqlite://")
    with engine.begin() as conn:
        conn.exec_driver_sql("CREATE TABLE dataset_versions (dataset_id TEXT, organization_id TEXT)")
        conn.exec_driver_sql("INSERT INTO dataset_versions VALUES ('0','org'), ('0','org'), ('1','other')")
        conn.exec_driver_sql(
            "CREATE TABLE recipe_revisions (id TEXT PRIMARY KEY, organization_id TEXT, recipe_id TEXT, "
            "created_at DATETIME, digest TEXT, definition JSON)"
        )
        conn.exec_driver_sql(
            "INSERT INTO recipe_revisions VALUES "
            "('old','org','0','2026-01-01','a','{}'), ('new','org','0','2026-02-01','b','{}'), "
            "('hidden','other','1','2026-02-01','c','{}'), ('offpage','org','999','2026-02-01','d','{}')"
        )

    def page(*args):
        return {"items": [{"id": str(i)} for i in range(size)], "next_cursor": "next"}

    monkeypatch.setattr(api, "page", page)
    statements = []

    @event.listens_for(engine, "before_cursor_execute")
    def capture(conn, cursor, statement, parameters, context, executemany):
        statements.append(statement)

    with Session(engine) as db:
        datasets = api.datasets(principal, db, limit=100, q="")
        assert len(statements) == int(bool(size))
        statements.clear()
        recipes = api.recipes(principal, db, limit=100)
        assert len(statements) == int(bool(size))
    assert datasets["next_cursor"] == recipes["next_cursor"] == "next"
    assert [row["versions_count"] for row in datasets["items"]] == [2 if i == 0 else 0 for i in range(size)]
    for i, row in enumerate(recipes["items"]):
        assert [rev["id"] for rev in row["revisions"]] == (["new", "old"] if i == 0 else [])
