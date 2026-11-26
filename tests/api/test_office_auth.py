import asyncio
import sys
from datetime import UTC, datetime, timedelta
from typing import Annotated
from uuid import uuid4

import httpx
import pytest
from allin_api import accounts, auth
from allin_api.accounts import administer
from allin_api.config import get_settings
from allin_api.database import get_session
from allin_api.routes.preventivos import _ensure_actor
from allin_persistence import Actor, AuditEvent, Base, build_session_factory
from allin_persistence.office_models import LocalAccount, LoginSession
from fastapi import Depends, FastAPI
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session


def test_local_account_console_preserves_accounts(office, monkeypatch, capsys):
    _, factory, _ = office
    monkeypatch.setattr(accounts, "get_session_factory", lambda: factory)

    def run(*arguments, passwords=()):
        answers = iter(passwords)
        monkeypatch.setattr(accounts.getpass, "getpass", lambda prompt: next(answers))
        monkeypatch.setattr(sys, "argv", ["accounts", *arguments])
        accounts.main()
        return capsys.readouterr().out

    assert run("list").splitlines() == ["admin\tadmin\tactiva", "reader\tviewer\tactiva"]
    with pytest.raises(SystemExit, match="No coinciden"):
        run("reset", "admin", passwords=["a", "b"])
    with pytest.raises(ValueError, match="ultimo administrador"):
        run("disable", "admin")
    assert "actualizada" in run("create", "backup", "--role", "admin", passwords=["abc123" * 2] * 2)
    run("disable", "admin")
    assert "admin\tadmin\tinactiva" in run("list").splitlines()
    run("enable", "admin")
    assert "admin\tadmin\tactiva" in run("list").splitlines()
    with pytest.raises(SystemExit):
        run("disable")
    assert "Falta el usuario" in capsys.readouterr().err


def test_rejected_account_creation_leaves_session_reusable(office):
    _, factory, _ = office
    with factory() as db:
        with pytest.raises(ValueError, match="12 a 200"):
            administer(db, "create", "invitado", "corta")
        administer(db, "create", "invitado", "clave-para-prueba")


def test_password_reset_at_upper_limit_clears_failure_count(office):
    _, factory, _ = office
    with factory() as db:
        reader = db.scalar(select(LocalAccount).where(LocalAccount.username == "reader"))
        reader.failures = 3
        db.commit()
        administer(db, "reset", "reader", "x" * 200)
        db.refresh(reader)
        assert reader.failures == 0


def test_console_can_disable_first_reader_before_any_admin_exists(tmp_path):
    engine = create_engine(f"sqlite:///{tmp_path / 'bootstrap.db'}")
    try:
        Base.metadata.create_all(engine)
        with build_session_factory(engine)() as db:
            administer(db, "create", "first.reader", "test-passphrase")
            administer(db, "disable", "first.reader")
            assert db.scalar(select(LocalAccount.active)) is False
    finally:
        engine.dispose()


@pytest.fixture
def office(tmp_path, monkeypatch):
    engine = create_engine(f"sqlite:///{tmp_path / 'office.db'}")
    Base.metadata.create_all(engine)
    factory = build_session_factory(engine)
    with factory() as db:
        administer(db, "create", "admin", "LongPassword1234", "admin")
        administer(db, "create", "reader", "LongPassword1234")
    monkeypatch.setenv("ALLIN_AUTH_ENABLED", "true")
    monkeypatch.setenv("ALLIN_PUBLIC_ORIGIN", "https://office:8443")
    monkeypatch.setenv("ALLIN_SHARED_ROOT", str(tmp_path))
    get_settings.cache_clear()
    monkeypatch.setattr(auth, "get_session_factory", lambda: factory)
    import allin_api.database as database

    monkeypatch.setattr(database, "get_session_factory", lambda: factory)
    app = FastAPI()
    app.add_middleware(auth.OfficeAccessMiddleware)
    app.include_router(auth.router)

    @app.post("/operation")
    def operate(db: Annotated[Session, Depends(get_session)]):
        actor = _ensure_actor(db)
        db.add(AuditEvent(actor_id=actor.id, entity_type="test", entity_id="1", action="edit"))
        db.commit()
        return {"actor": str(actor.id)}

    @app.get("/query")
    def query():
        return {"ok": True}

    yield app, factory, tmp_path
    get_settings.cache_clear()
    engine.dispose()


def test_roles_csrf_revocation_and_actor(office):
    app, factory, _ = office

    async def check():
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="https://office:8443"
        ) as client:
            assert (await client.get("/query")).status_code == 401
            assert (
                await client.post(
                    "/auth/login", json={"username": "reader", "password": "LongPassword1234"}
                )
            ).status_code == 403
            origin = {"Origin": "https://office:8443"}
            login = await client.post(
                "/auth/login",
                headers=origin,
                json={"username": "reader", "password": "LongPassword1234"},
            )
            assert login.status_code == 200
            assert "HttpOnly" in login.headers["set-cookie"]
            assert "Secure" in login.headers["set-cookie"]
            headers = {**origin, "X-Allin-CSRF": login.json()["csrf_token"]}
            assert (await client.get("/query")).status_code == 200
            assert (await client.post("/operation", headers=headers)).status_code == 403
            assert (await client.post("/auth/logout", headers=headers)).status_code == 200
            login = await client.post(
                "/auth/login",
                headers=origin,
                json={"username": "admin", "password": "LongPassword1234"},
            )
            headers["X-Allin-CSRF"] = login.json()["csrf_token"]
            assert (await client.post("/operation", headers=origin)).status_code == 403
            response = await client.post("/operation", headers=headers)
            assert response.status_code == 200
            with factory() as db:
                actor = db.scalar(select(Actor).where(Actor.display_name == "admin"))
                assert response.json()["actor"] == str(actor.id)
                assert (
                    db.scalar(select(AuditEvent.actor_id).where(AuditEvent.action == "edit"))
                    == actor.id
                )
                administer(db, "reset", "admin", "AnotherPassword123")
            assert (await client.get("/query")).status_code == 401

    asyncio.run(check())


def test_viewer_every_existing_write_route_is_blocked(office):
    from allin_api.main import app as real_app

    async def check():
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=real_app), base_url="https://office:8443"
        ) as client:
            login = await client.post(
                "/auth/login",
                headers={"Origin": "https://office:8443"},
                json={"username": "reader", "password": "LongPassword1234"},
            )
            headers = {"Origin": "https://office:8443", "X-Allin-CSRF": login.json()["csrf_token"]}
            count = 0
            for path, operations in real_app.openapi()["paths"].items():
                for method in {key.upper() for key in operations} - auth.SAFE:
                    if path.startswith("/auth/"):
                        continue
                    response = await client.request(method, path, headers=headers)
                    assert response.status_code == 403, (method, path, response.text)
                    count += 1
            assert count > 20

    asyncio.run(check())


def test_password_change_revokes_sessions_and_preserves_the_account(office):
    app, factory, _ = office
    origin = {"Origin": "https://office:8443"}

    async def check():
        options = {
            "transport": httpx.ASGITransport(app=app),
            "base_url": "https://office:8443",
        }
        async with httpx.AsyncClient(**options) as current, httpx.AsyncClient(**options) as other:
            old = {"username": "reader", "password": "LongPassword1234"}
            for client in (current, other):
                response = await client.post("/auth/login", headers=origin, json=old)
                assert response.status_code == 200, response.text
            token = (await current.get("/auth/me")).json()["csrf_token"]
            headers = {**origin, "X-Allin-CSRF": token}
            change = {"current_password": "incorrecta", "new_password": "NewPassword12345"}
            rejected = await current.post("/auth/password", headers=headers, json=change)
            assert rejected.status_code == 400
            assert (await current.get("/auth/me")).status_code == 200
            change["current_password"] = old["password"]
            applied = await current.post("/auth/password", headers=headers, json=change)
            assert applied.json() == {"ok": True, "login_required": True}
            for client in (current, other):
                assert (await client.get("/auth/me")).status_code == 401
            assert (await current.post("/auth/login", headers=origin, json=old)).status_code == 401
            changed = {**old, "password": change["new_password"]}
            assert (
                await current.post("/auth/login", headers=origin, json=changed)
            ).status_code == 200
            assert (await current.get("/auth/me")).json()["role"] == "viewer"

    asyncio.run(check())
    with factory() as session:
        assert session.scalar(select(AuditEvent).where(AuditEvent.action == "password_changed"))


def test_same_origin_matches_the_default_port_of_the_request_scheme():
    assert auth.same_origin("http://office:80", "http://office")
    assert auth.same_origin("https://office:443", "https://office")
    assert not auth.same_origin("http://office:443", "http://office")


@pytest.mark.parametrize(
    "origin", [None, "", "https://office:invalid", "https://office/?preview=1"]
)
def test_same_origin_requires_an_origin_without_a_path_or_query(origin):
    assert not auth.same_origin(origin, "https://office")
    assert not auth.same_origin("https://office/auth", "https://office")
    assert not auth.same_origin("https://office/#preview", "https://office")
    assert auth.same_origin("https://office/", "https://office")


@pytest.fixture
def office_clock(monkeypatch):
    now = datetime(2026, 8, 31, 14, tzinfo=UTC)

    class Clock(datetime):
        @classmethod
        def now(cls, tz=None):
            return now.astimezone(tz)

    monkeypatch.setattr(auth, "datetime", Clock)
    return now


def test_office_session_lifetime_and_logout_are_applied_to_the_current_account(
    office, office_clock, monkeypatch
):
    app, factory, _ = office
    now = office_clock
    monkeypatch.setenv("ALLIN_SESSION_HOURS", "2")
    get_settings.cache_clear()
    with factory.begin() as session:
        reader = session.scalar(select(LocalAccount).where(LocalAccount.username == "reader"))
        reader.failures = 3
        reader.locked_until = now
        actor_id = reader.actor_id
        session.add_all(
            LoginSession(
                token_hash=auth.token_hash(value),
                actor_id=reader.actor_id,
                csrf_token="test-session",
                expires_at=expiry,
            )
            for value, expiry in (
                ("expired", now - timedelta(seconds=1)),
                ("boundary", now),
                ("other", now + timedelta(minutes=1)),
                ("x" * 200, now + timedelta(minutes=1)),
            )
        )

    async def check():
        origin = {"Origin": "https://office:8443"}
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="https://office:8443"
        ) as client:
            login = await client.post(
                "/auth/login",
                headers=origin,
                json={"username": " READER ", "password": "LongPassword1234"},
            )
            assert login.status_code == 200, login.text
            assert login.json()["enabled"] is True
            assert "Max-Age=7200" in login.headers["set-cookie"]
            current = auth.token_hash(client.cookies[auth.COOKIE])
            with factory() as session:
                assert session.get(LoginSession, auth.token_hash("expired")) is None
                assert session.get(LoginSession, auth.token_hash("boundary")) is not None
                assert auth.utc(session.get(LoginSession, current).expires_at) == now + timedelta(
                    hours=2
                )
                assert session.get(LocalAccount, actor_id).failures == 0
            assert auth.identity("boundary") is None
            assert auth.identity("x" * 200)["username"] == "reader"
            assert auth.identity("x" * 201) is None
            response = await client.get("/auth/me")
            assert response.json()["enabled"] is True
            assert response.headers["Cache-Control"] == "no-store"
            assert response.headers["X-Content-Type-Options"] == "nosniff"
            headers = {**origin, "X-Allin-CSRF": response.json()["csrf_token"]}
            logout = await client.post("/auth/logout", headers=headers)
            assert logout.json() == {"ok": True}
            assert "HttpOnly" in logout.headers["set-cookie"]
            assert "Max-Age=0" in logout.headers["set-cookie"]
            with factory() as session:
                assert session.get(LoginSession, current) is None
                assert session.get(LoginSession, auth.token_hash("other")) is not None
            with factory.begin() as session:
                session.get(LocalAccount, actor_id).active = False
            assert auth.identity("other") is None

    asyncio.run(check())


def test_invalid_password_locks_the_account_at_the_fifth_failure(office, office_clock):
    app, factory, _ = office
    with factory.begin() as session:
        reader = session.scalar(select(LocalAccount).where(LocalAccount.username == "reader"))
        reader.failures = 4
        actor_id = reader.actor_id

    async def check():
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="https://office:8443"
        ) as client:
            response = await client.post(
                "/auth/login",
                headers={"Origin": "https://office:8443"},
                json={"username": "reader", "password": "wrong-password"},
            )
            assert response.status_code == 401
            assert "set-cookie" not in response.headers

    asyncio.run(check())
    with factory() as session:
        reader = session.get(LocalAccount, actor_id)
        assert reader.failures == 5
        assert auth.utc(reader.locked_until) == office_clock + timedelta(minutes=15)


@pytest.mark.parametrize("active, locked", [(False, False), (True, True)])
def test_office_rejects_correct_password_for_unavailable_account(
    office, office_clock, active, locked
):
    app, factory, _ = office
    with factory.begin() as session:
        reader = session.scalar(select(LocalAccount).where(LocalAccount.username == "reader"))
        reader.active = active
        reader.locked_until = office_clock + timedelta(minutes=1) if locked else None

    async def check():
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="https://office:8443"
        ) as client:
            response = await client.post(
                "/auth/login",
                headers={"Origin": "https://office:8443"},
                json={"username": "reader", "password": "LongPassword1234"},
            )
            assert response.status_code == 401
            assert "set-cookie" not in response.headers

    asyncio.run(check())


def test_office_ui_and_api_have_distinct_cache_policies(office, monkeypatch):
    app, _, _ = office

    @app.get("/")
    @app.get("/assets/test.js")
    def web():
        return {"ok": True}

    @app.get("/health")
    def health():
        return {"ok": True}

    async def check():
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="https://office:8443"
        ) as client:
            for path in ("/", "/assets/test.js"):
                result = await client.get(path)
                assert result.json() == {"ok": True}
                assert "Cache-Control" not in result.headers
            health = await client.get("/health")
            assert health.status_code == 200
            assert health.headers["Cache-Control"] == "no-store"
            assert (await client.get("/query")).status_code == 401
            monkeypatch.setenv("ALLIN_AUTH_ENABLED", "false")
            get_settings.cache_clear()
            assert (await client.get("/query")).json() == {"ok": True}
            assert (await client.get("/auth/me")).json() == {"enabled": False, "role": "admin"}
            disabled_login = await client.post(
                "/auth/login", json={"username": "reader", "password": "LongPassword1234"}
            )
            assert disabled_login.status_code == 404

    asyncio.run(check())


def test_office_capacity_and_ingestions_are_visible_only_to_admins(office, monkeypatch):
    from allin_api import office_status
    from allin_persistence.office_models import SourceCapture

    app, factory, shared = office
    monkeypatch.setattr(office_status, "get_session_factory", lambda: factory)
    app.include_router(office_status.router)
    origin = {"Origin": "https://office:8443"}
    with factory.begin() as session:
        now = datetime.now(UTC)
        capture = SourceCapture(
            identity="office-status-test",
            source="stock",
            status="stored",
            target_day=now.date(),
            captured_at=now,
            manifest={},
            packet_path="synthetic",
        )
        session.add(capture)
        session.flush()
        capture_id = str(capture.id)

    async def check():
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="https://office:8443"
        ) as client:

            async def login(username):
                response = await client.post(
                    "/auth/login",
                    headers=origin,
                    json={"username": username, "password": "LongPassword1234"},
                )
                assert response.status_code == 200, response.text

            await login("reader")
            assert (await client.get("/system/capacity")).status_code == 403
            assert (await client.get("/system/ingestions")).status_code == 403
            await login("admin")
            version = await client.get("/system/version")
            assert version.json() == {"version": get_settings().allin_version, "maintenance": False}
            assert (await client.get("/system/capacity")).json() == {"status": "not_measured"}
            (shared / "capacity.json").write_text('{"status":"measured"}', encoding="utf-8")
            assert (await client.get("/system/capacity")).json() == {"status": "measured"}
            captures = (await client.get("/system/ingestions")).json()
            assert [(row["id"], row["status"]) for row in captures] == [(capture_id, "stored")]
            (shared / "maintenance.json").write_text("{}", encoding="utf-8")
            assert (await client.get("/system/version")).json()["maintenance"] is True

    asyncio.run(check())


def test_ingestion_retry_detaches_failed_group_and_audits_once(office, monkeypatch):
    from allin_api import office_status
    from allin_persistence import ExcelImportJob
    from allin_persistence.office_models import SourceCapture

    app, factory, _ = office
    monkeypatch.setattr(office_status, "get_session_factory", lambda: factory)
    app.include_router(office_status.router)
    with factory.begin() as session:
        actor_id = session.scalar(select(LocalAccount.actor_id).where(LocalAccount.role == "admin"))
        failed = ExcelImportJob(status="failed", requested_by=actor_id, selected_files=[])
        ready = ExcelImportJob(status="ready", requested_by=actor_id, selected_files=[])
        session.add_all([failed, ready])
        session.flush()
        failed_id, ready_id = failed.id, ready.id
        now = datetime.now(UTC)
        captures = {
            name: SourceCapture(
                identity=name,
                source=source,
                status=status,
                target_day=now.date(),
                captured_at=now,
                manifest={},
                packet_path="synthetic",
                job_id=job_id,
                error="Revisar captura",
            )
            for name, source, status, job_id in (
                ("failed", "salidas", "review_required", failed_id),
                ("failed_peer", "kilometraje", "verified", failed_id),
                ("awaiting", "salidas", "review_required", ready_id),
                ("unassigned", "stock", "review_required", None),
            )
        }
        session.add_all(captures.values())
        session.flush()
        ids = {name: row.id for name, row in captures.items()}

    async def check():
        origin = {"Origin": "https://office:8443"}
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="https://office:8443"
        ) as client:
            login = await client.post(
                "/auth/login",
                headers=origin,
                json={"username": "admin", "password": "LongPassword1234"},
            )
            assert login.status_code == 200, login.text
            headers = {**origin, "X-Allin-CSRF": login.json()["csrf_token"]}

            async def retry(capture_id):
                return await client.post(f"/system/ingestions/{capture_id}/retry", headers=headers)

            for capture_id in (uuid4(), ids["failed_peer"], ids["unassigned"]):
                response = await retry(capture_id)
                assert response.status_code == 409
                assert response.json()["detail"] == "Esta captura no admite un reintento."
            response = await retry(ids["awaiting"])
            assert response.status_code == 409
            assert "confirma las advertencias" in response.json()["detail"]
            response = await retry(ids["failed"])
            assert response.status_code == 200
            assert response.json() == {"ok": True}
            assert (await retry(ids["failed"])).status_code == 409

    asyncio.run(check())
    with factory() as session:
        rows = {name: session.get(SourceCapture, capture_id) for name, capture_id in ids.items()}
        for row in (rows["failed"], rows["failed_peer"]):
            assert (row.status, row.job_id, row.error) == ("verified", None, None)
        assert rows["awaiting"].job_id == ready_id
        assert rows["awaiting"].error == "Revisar captura"
        assert session.get(ExcelImportJob, failed_id).status == "failed"
        event = session.scalars(
            select(AuditEvent).where(AuditEvent.action == "ingestion_retry")
        ).one()
        assert event.actor_id == actor_id
        assert event.entity_type == "source_capture"
        assert event.entity_id == str(ids["failed"])
        assert event.new_values == {"previous_job": str(failed_id)}


def test_existing_http_mode_keeps_login_csrf_and_viewer_permissions(office, monkeypatch):
    app, _, _ = office
    monkeypatch.setenv("APP_ENV", "office")
    monkeypatch.setenv("ALLIN_PUBLIC_ORIGIN", "http://office")
    monkeypatch.setenv("ALLIN_ALLOW_OFFICE_HTTP", "true")
    monkeypatch.setenv("ALLIN_COOKIE_SECURE", "false")
    get_settings.cache_clear()

    async def check():
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://office"
        ) as client:
            response = await client.post(
                "/auth/login",
                headers={"Origin": "http://office"},
                json={"username": "admin", "password": "LongPassword1234"},
            )
            assert response.status_code == 200
            assert "HttpOnly" in response.headers["set-cookie"]
            assert "; Secure" not in response.headers["set-cookie"]
            headers = {"Origin": "http://office", "X-Allin-CSRF": response.json()["csrf_token"]}
            assert (await client.get("/query")).status_code == 200
            assert (await client.post("/operation", headers=headers)).status_code == 200
            assert (
                await client.post("/operation", headers={"Origin": "http://office"})
            ).status_code == 403
            assert (
                await client.post("/operation", headers={**headers, "Origin": "http://elsewhere"})
            ).status_code == 403
            assert (await client.post("/auth/logout", headers=headers)).status_code == 200

            response = await client.post(
                "/auth/login",
                headers={"Origin": "http://office"},
                json={"username": "reader", "password": "LongPassword1234"},
            )
            assert response.status_code == 200
            headers["X-Allin-CSRF"] = response.json()["csrf_token"]
            assert (await client.get("/query")).status_code == 200
            assert (await client.post("/operation", headers=headers)).status_code == 403
            assert (await client.post("/auth/logout", headers=headers)).status_code == 200

    asyncio.run(check())
