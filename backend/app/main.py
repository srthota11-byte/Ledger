import os
import re

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.ask_ai import build_ask_router
from app.api.router import build_router
from app.ask_ai import AskAdapter, OllamaAdapter
from app.database import Database, create_database


def create_app(
    database: Database | None = None, *, ask_adapter: AskAdapter | None = None
) -> FastAPI:
    database = database or create_database()
    database.create_all()
    application = FastAPI(
        title="Ledger API",
        version="0.1.0",
        description=(
            "Local-first personal finance API. "
            "Not configured for public multi-user hosting."
        ),
    )
    application.add_middleware(
        CORSMiddleware,
        allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
        allow_credentials=False,
        allow_methods=["*"],
        allow_headers=["*"],
        expose_headers=["Content-Disposition"],
    )
    application.include_router(build_router(database))
    if ask_adapter is None:
        port = os.environ.get("LEDGER_OLLAMA_PORT", "11434")
        parsed_port = int(port) if re.fullmatch(r"[0-9]{1,5}", port) else 0
        ask_adapter = OllamaAdapter(parsed_port)
    application.include_router(build_ask_router(database, ask_adapter))
    return application


app = create_app()
