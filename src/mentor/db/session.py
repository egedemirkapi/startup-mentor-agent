from pathlib import Path

from sqlmodel import SQLModel, create_engine


def get_engine(db_path: Path):
    return create_engine(
        f"sqlite:///{db_path}",
        connect_args={"check_same_thread": False},
    )


def init_db(engine) -> None:
    from mentor.db import models  # noqa: F401
    SQLModel.metadata.create_all(engine)
