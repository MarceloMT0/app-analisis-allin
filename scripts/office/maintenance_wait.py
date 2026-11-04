"""Wait for an existing publication to finish before stopping services."""

import time

from allin_api.config import get_settings
from sqlalchemy import create_engine, text

engine = create_engine(get_settings().database_url)
deadline = time.monotonic() + 1800
try:
    while time.monotonic() < deadline:
        with engine.connect() as db:
            locked = db.scalar(text("SELECT pg_try_advisory_lock(856710321)"))
            if locked:
                try:
                    busy = db.scalar(
                        text("SELECT count(*) FROM recalculation_jobs WHERE status='running'")
                    )
                    busy += db.scalar(
                        text(
                            "SELECT count(*) FROM excel_import_jobs "
                            "WHERE status IN ('validating','importing')"
                        )
                    )
                    if not busy:
                        print("Sin trabajos activos.")
                        break
                finally:
                    db.execute(text("SELECT pg_advisory_unlock(856710321)"))
        time.sleep(2)
    else:
        raise SystemExit("Trabajo activo o interrumpido: mantenimiento conservado para revision.")
finally:
    engine.dispose()
