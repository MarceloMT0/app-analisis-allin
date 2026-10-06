from collections.abc import Iterator
from functools import lru_cache

from allin_persistence import build_engine, build_session_factory
from sqlalchemy import Engine
from sqlalchemy.orm import Session, sessionmaker

from allin_api.config import get_settings


@lru_cache
def get_engine() -> Engine:
    return build_engine(get_settings().database_url)


@lru_cache
def get_session_factory() -> sessionmaker[Session]:
    return build_session_factory(get_engine())


def get_session() -> Iterator[Session]:
    with get_session_factory()() as session:
        yield session
