"""Enable query statistics exclusively on the independent local Allin database."""

from allin_api.config import get_settings
from allin_persistence import build_engine
from sqlalchemy import text
from sqlalchemy.engine import make_url


def main():
    url = get_settings().database_url
    parsed = make_url(url)
    if (
        parsed.host not in {"localhost", "127.0.0.1"}
        or parsed.port != 5434
        or parsed.database != "allin_analisis"
    ):
        raise RuntimeError("Este comando solo admite la copia local allin_analisis en 5434.")
    engine = build_engine(url)
    try:
        with engine.begin() as connection:
            if "pg_stat_statements" not in connection.scalar(text("SHOW shared_preload_libraries")):
                raise RuntimeError(
                    "Inicia primero el PostgreSQL de esta copia con Compose actualizado."
                )
            connection.execute(text("CREATE EXTENSION IF NOT EXISTS pg_stat_statements"))
            for table in (
                "import_source_rows",
                "query_erp_codes",
                "query_erp_descriptions",
                "published_query_data",
            ):
                connection.execute(text("ANALYZE " + table))
            print("Seguimiento de consultas habilitado; estadísticas actualizadas en esta copia.")
    finally:
        engine.dispose()


if __name__ == "__main__":
    main()
