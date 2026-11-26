import asyncio
from datetime import UTC, date, datetime, timedelta
from types import SimpleNamespace

import httpx
import pytest
from allin_api import accounts, office_status
from allin_persistence.office_models import LocalAccount, LoginSession, SourceCapture
from fastapi import FastAPI
from sqlalchemy import select
from test_compatibility_api import db as db


def test_password_limits_reject_invalid_input_before_hashing(monkeypatch):
    hashed = []
    monkeypatch.setattr(accounts, "hasher", SimpleNamespace(hash=hashed.append))
    for password in (None, "", "x" * 11, "x" * 201):
        with pytest.raises(ValueError, match="12 a 200"):
            accounts._password_hash(password)
    assert not hashed
    for password in ("x" * 12, "x" * 200):
        accounts._password_hash(password)
    assert [len(value) for value in hashed] == [12, 200]


def test_local_account_reset_revokes_only_the_selected_accounts_sessions(db, monkeypatch):
    factory, _, _ = db
    monkeypatch.setattr(accounts, "hasher", SimpleNamespace(hash=lambda _: "synthetic-hash"))
    monkeypatch.setattr(accounts.getpass, "getuser", lambda: "qa-user")
    with factory() as session:
        accounts.administer(session, "create", "qa.target", "synthetic test input")
        accounts.administer(session, "create", "qa.other", "synthetic test input")
        users = dict(session.execute(select(LocalAccount.username, LocalAccount.actor_id)).all())
        session.add_all(
            LoginSession(
                token_hash=key,
                actor_id=users[username],
                csrf_token="test-token",
                expires_at=datetime.now(UTC) + timedelta(hours=1),
            )
            for key, username in (("first", "qa.target"), ("second", "qa.other"))
        )
        session.commit()
        accounts.administer(session, "reset", "qa.target", "synthetic new input")
        assert list(session.scalars(select(LoginSession.actor_id))) == [users["qa.other"]]


def test_source_freshness_selects_each_sources_latest_and_last_success(db, tmp_path, monkeypatch):
    factory, _, _ = db
    monkeypatch.setattr(
        office_status, "get_settings", lambda: SimpleNamespace(allin_shared_root=tmp_path)
    )
    monkeypatch.setattr(office_status, "get_session_factory", lambda: factory)
    monkeypatch.setattr(office_status, "automatic_sources", lambda root: ["salidas", "stock"])
    monkeypatch.setattr(office_status, "bridge_status", lambda root: {})
    now = datetime(2026, 10, 15, tzinfo=UTC)
    with factory.begin() as session:
        for index, (source, status) in enumerate(
            (
                ("salidas", "published"),
                ("salidas", "verified"),
                ("stock", "stored"),
                ("kilometraje", "published"),
            )
        ):
            session.add(
                SourceCapture(
                    identity=f"capture-{index}",
                    source=source,
                    target_day=date(2026, 10, 10 + index),
                    captured_at=now + timedelta(hours=index),
                    status=status,
                    manifest={},
                    packet_path="synthetic",
                )
            )
    application = FastAPI()
    application.include_router(office_status.router)

    async def read():
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=application), base_url="http://test"
        ) as client:
            return await client.get("/system/sources")

    response = asyncio.run(read())
    assert response.status_code == 200, response.text
    body = response.json()
    assert [(row["source"], row["status"], row["last_success_day"]) for row in body] == [
        ("salidas", "verified", "2026-10-10"),
        ("stock", "stored", "2026-10-12"),
    ]
