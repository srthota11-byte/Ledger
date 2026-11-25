from dataclasses import dataclass
from pathlib import Path

from sqlalchemy import create_engine, inspect, text
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker


class Base(DeclarativeBase):
    pass


@dataclass
class Database:
    engine: object
    session_factory: sessionmaker[Session]

    def create_all(self) -> None:
        Base.metadata.create_all(self.engine)
        # create_all adds tables, but does not add columns to an existing SQLite table.
        with self.engine.begin() as connection:
            columns = {column["name"] for column in inspect(connection).get_columns("transactions")}
            if "kind_confirmed" not in columns:
                connection.execute(text(
                    "ALTER TABLE transactions ADD COLUMN kind_confirmed BOOLEAN NOT NULL DEFAULT 0"
                ))


def create_database(url: str = "sqlite:///./data/ledger.db") -> Database:
    if url.startswith("sqlite:///./"):
        Path(url.removeprefix("sqlite:///./")).parent.mkdir(parents=True, exist_ok=True)
    engine = create_engine(url, connect_args={"check_same_thread": False})
    return Database(engine=engine, session_factory=sessionmaker(engine, expire_on_commit=False))


def get_session():
    raise RuntimeError("Session dependency is configured by create_app")
