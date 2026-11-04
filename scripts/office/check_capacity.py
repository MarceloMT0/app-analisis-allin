from allin_api.config import get_settings
from allin_persistence import build_engine, build_session_factory
from allin_worker.capacity import check_capacity

settings = get_settings()
engine = build_engine(settings.database_url)
try:
    with build_session_factory(engine)() as session:
        if not check_capacity(session, settings.allin_shared_root):
            raise SystemExit("Capacidad insuficiente. Se conserva el servicio de consulta.")
finally:
    engine.dispose()
