from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.router import build_router
from app.database import Database, create_database


def create_app(database: Database | None = None) -> FastAPI:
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
    return application


app = create_app()
