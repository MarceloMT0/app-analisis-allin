from uuid import uuid4

from allin_persistence import Actor, Base, build_engine, build_session_factory
from sqlalchemy import inspect, text


def test_engine_refreshes_a_closed_pooled_connection_and_accepts_explicit_echo(tmp_path):
    url = "sqlite+pysqlite:///" + str(tmp_path / "pool.sqlite")
    engine = build_engine(url)
    traced = build_engine(url, echo=True)
    try:
        assert engine.echo is False
        assert traced.echo is True
        with engine.connect() as connection:
            assert connection.scalar(text("SELECT 1")) == 1
            pooled_connection = connection.connection.dbapi_connection
        pooled_connection.close()
        with engine.connect() as connection:
            assert connection.scalar(text("SELECT 1")) == 1
    finally:
        engine.dispose()
        traced.dispose()


def test_committed_session_retains_loaded_actor_identity():
    engine = build_engine("sqlite+pysqlite://")
    try:
        Base.metadata.create_all(engine)
        with build_session_factory(engine)() as session:
            actor = Actor(id=uuid4(), display_name="QA sesión")
            session.add(actor)
            session.commit()
            assert inspect(actor).expired is False
        assert actor.display_name == "QA sesión"
    finally:
        engine.dispose()
