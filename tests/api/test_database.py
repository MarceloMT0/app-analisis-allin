import asyncio
from types import SimpleNamespace
from typing import Annotated
from unittest.mock import MagicMock

import httpx
import pytest
from allin_api import database
from fastapi import Depends, FastAPI
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session


class DriverFailure(RuntimeError):
    def __init__(self, sqlstate):
        super().__init__("consulta interrumpida")
        self.sqlstate = sqlstate


@pytest.mark.parametrize(
    ("method", "sqlstate", "status"),
    [("GET", "57014", 504), ("GET", "23505", 500), ("POST", "57014", 500)],
)
def test_postgres_session_translates_only_cancelled_reads(monkeypatch, method, sqlstate, status):
    session = MagicMock()
    session.__enter__.return_value = session
    session.bind = SimpleNamespace(dialect=SimpleNamespace(name="postgresql"))
    session.info = {}
    monkeypatch.setattr(database, "get_session_factory", lambda: lambda: session)
    app = FastAPI()

    @app.api_route("/query", methods=["GET", "POST"])
    def query(_session: Annotated[Session, Depends(database.get_session)]):
        raise DBAPIError("synthetic query", None, DriverFailure(sqlstate))

    async def check():
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app, raise_app_exceptions=False),
            base_url="http://test",
        ) as client:
            response = await client.request(method, "/query")
            assert response.status_code == status
            if status == 504:
                assert "excedió el tiempo permitido" in response.json()["detail"]

    asyncio.run(check())
    session.__exit__.assert_called_once()
    if method == "GET":
        assert str(session.execute.call_args.args[0]) == "SET LOCAL statement_timeout = '15s'"
    else:
        session.execute.assert_not_called()
    if status == 504:
        session.rollback.assert_called_once()
    else:
        session.rollback.assert_not_called()
