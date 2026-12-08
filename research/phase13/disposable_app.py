"""Reproduce the fictional Ledger-open condition, refusing existing databases."""

import argparse
import sys
import tempfile
from pathlib import Path


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--directory", type=Path, required=True)
    args = parser.parse_args()
    directory = args.directory.resolve()
    if not directory.is_relative_to(Path(tempfile.gettempdir()).resolve()):
        raise ValueError("Only a disposable temporary directory is allowed")
    database_file = directory / "fictional.db"
    if database_file.exists():
        raise ValueError("Refusing an existing database; choose a fresh directory")
    directory.mkdir(parents=True, exist_ok=True)
    root = Path(__file__).resolve().parents[2]
    sys.path.insert(0, str(root / "backend"))
    import uvicorn
    from app.api.router import build_router
    from app.database import create_database
    from fastapi import FastAPI
    from fastapi.middleware.cors import CORSMiddleware
    from fastapi.testclient import TestClient

    db = create_database("sqlite:///" + str(database_file))
    db.create_all()
    app = FastAPI()
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["http://127.0.0.1:5189"],
        allow_methods=["*"],
        allow_headers=["*"],
        expose_headers=["Content-Disposition"],
    )
    app.include_router(build_router(db))

    @app.get("/audit/database")
    def audit():
        return {
            "database": str(database_file),
            "purpose": "disposable fictional benchmark",
        }

    print("Verified disposable database:", database_file, flush=True)
    records = [
        ("Fictional Cafe", -1234, "Food and dining", "expense"),
        ("Fictional Salary", 100000, "Income", "income"),
        ("Fictional Market", -4500, "Groceries", "expense"),
    ]
    with TestClient(app) as client:
        for i, (description, amount, category, kind) in enumerate(records):
            response = client.post(
                "/api/transactions",
                json={
                    "date": f"2026-12-0{i + 1}",
                    "description": description,
                    "amount_cents": amount,
                    "category": category,
                    "kind": kind,
                    "account": "Fictional demo",
                },
            )
            response.raise_for_status()
    uvicorn.run(app, host="127.0.0.1", port=8019)


if __name__ == "__main__":
    main()
