"""Exercise the actual router without importing main's default on-disk database."""

import json
from contextlib import contextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api.router import build_router
from app.database import create_database

SIGNED_MAPPING = {
    "date": "Date",
    "description": "Description",
    "amount": "Amount",
    "account": "Account",
}


@contextmanager
def api_client(path: Path, *, raise_server_exceptions=True):
    database = create_database(f"sqlite:///{path}")
    database.create_all()
    app = FastAPI()
    app.include_router(build_router(database))
    try:
        with TestClient(app, raise_server_exceptions=raise_server_exceptions) as client:
            yield client, database
    finally:
        database.engine.dispose()


def upload(client, route, content, key="fictional-baseline", mapping=None, positive_is="credit"):
    return client.post(
        f"/api/imports/{route}",
        files={"file": ("fictional.csv", content, "text/csv")},
        data={
            "mapping": json.dumps(mapping or SIGNED_MAPPING),
            "positive_is": positive_is,
            "idempotency_key": key,
        },
    )


def require(response, status=200):
    if response.status_code != status:
        raise AssertionError(f"Expected {status}, received {response.status_code}")
    return response.json()


def assert_totals(client, expected):
    observed = require(client.get("/api/dashboard"))
    for field, value in expected.items():
        assert observed[field] == value, (field, value, observed[field])
    return {field: observed[field] for field in expected}
