from collections.abc import Iterator
from functools import lru_cache

from allin_persistence import build_engine, build_session_factory
from fastapi import HTTPException, Request
from sqlalchemy import Engine, text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session, sessionmaker

from allin_api.config import get_settings


@lru_cache
def get_engine() -> Engine:
    return build_engine(get_settings().database_url)


@lru_cache
def get_session_factory() -> sessionmaker[Session]:
    return build_session_factory(get_engine())


def get_session(request: Request) -> Iterator[Session]:
    with get_session_factory()() as session:
        session.info["actor_id"] = getattr(request.state, "actor_id", None)
        if request.method == "GET" and session.bind.dialect.name == "postgresql":
            session.execute(text("SET LOCAL statement_timeout = '15s'"))
        try:
            yield session
        except DBAPIError as error:
            if request.method == "GET" and getattr(error.orig, "sqlstate", None) == "57014":
                session.rollback()
                raise HTTPException(
                    504, "La consulta excedió el tiempo permitido. Vuelve a intentarlo."
                ) from None
            raise
