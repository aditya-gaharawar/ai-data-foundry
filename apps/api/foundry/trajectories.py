"""Capture and replay a closed warehouse task in an ephemeral SQLite database."""

import sqlite3
from contextlib import closing

from .verification import Task


def execute(task: Task):
    if task.topic != "inventory" or not 1 <= task.b <= task.a <= 9999:
        raise ValueError("Expected a bounded inventory task")
    with closing(sqlite3.connect(":memory:")) as db:
        db.execute("CREATE TABLE inventory (sku TEXT PRIMARY KEY, units INTEGER CHECK(units>=0))")
        db.execute("INSERT INTO inventory VALUES ('A',?)", (task.a,))
        steps = []

        def read():
            return db.execute("SELECT units FROM inventory WHERE sku='A'").fetchone()[0]

        steps.append({"tool": "lookup", "arguments": {"sku": "A"}, "observation": {"units": read()}})
        changed = db.execute(
            "UPDATE inventory SET units=units-? WHERE sku='A' AND units>=?", (task.b, task.b)
        )
        steps.append(
            {
                "tool": "ship",
                "arguments": {"sku": "A", "quantity": task.b},
                "observation": {"updated": changed.rowcount},
            }
        )
        result = read()
        steps.append({"tool": "lookup", "arguments": {"sku": "A"}, "observation": {"units": result}})
        if changed.rowcount != 1 or not task.accepts(str(result)):
            raise ValueError("Unexpected warehouse state")
        return {"environment": "sqlite.inventory@1", "steps": steps, "reward": 1, "final_units": result}


def replay(task, trace):
    # Rebuild only known actions from the task. Never execute a supplied trace.
    return trace == execute(task)
