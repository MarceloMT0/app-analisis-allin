import argparse
import logging
from pathlib import Path
from threading import Event

from allin_worker.calculate_preventivos import (
    calculate_preventivos,
    close_worker_resources,
    run_next_job,
)
from allin_worker.config import get_worker_settings
from allin_worker.excel_imports import process_next_excel_import
from allin_worker.import_batch import import_batch


def work(database_url: str, interval: float = 3.0, source_root: Path | None = None) -> None:
    """Keep consuming persistent jobs; failed jobs stay visible for diagnosis."""
    stop = Event()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    logging.info("Worker Allin iniciado. Esperando importaciones y recalculos.")
    reconciled_stock = False
    try:
        while not stop.is_set():
            try:
                settings = get_worker_settings()
                if (settings.allin_shared_root / "maintenance.json").exists():
                    stop.wait(interval)
                    continue
                if settings.app_env == "office":
                    from allin_worker.calculate_preventivos import worker_resources
                    from allin_worker.capacity import check_capacity

                    _, factory = worker_resources(database_url)
                    with factory() as capacity_session:
                        if not check_capacity(capacity_session, settings.allin_shared_root):
                            stop.wait(interval)
                            continue
                if settings.allin_ingestion_enabled:
                    from allin_worker.office_ingestion import process_office_ingestion

                    process_office_ingestion(
                        database_url,
                        settings.allin_shared_root,
                        source_root or settings.allin_source_batch_root,
                    )
                if not reconciled_stock:
                    from allin_persistence.stock import enqueue_stock

                    from allin_worker.calculate_preventivos import worker_resources

                    with worker_resources(database_url)[1]() as stock_session:
                        enqueue_stock(stock_session)
                        stock_session.commit()
                    reconciled_stock = True
                result = run_next_job(database_url)
                if result:
                    if result.status == "reused":
                        logging.info("Publicacion reutilizada: %s", result.calculation_run_id)
                    else:
                        logging.info("Recalculo publicado: %s", result.calculation_run_id)
                    continue
                if process_next_excel_import(
                    database_url, source_root or get_worker_settings().allin_source_batch_root
                ):
                    logging.info("Etapa de importacion Excel procesada.")
                    continue
            except Exception as exc:
                # Do not dump connection strings or operational data into the console.
                logging.error(
                    "No se completo el trabajo (%s). Revisar su estado.", type(exc).__name__
                )
            stop.wait(interval)
    except KeyboardInterrupt:
        logging.info("Worker detenido.")
    finally:
        close_worker_resources()


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(levelname)s %(message)s")
    parser = argparse.ArgumentParser(description="Worker local de appAllin")
    subcommands = parser.add_subparsers(dest="command")
    import_command = subcommands.add_parser(
        "import-batch", description="Importa un lote XLSX inmutable a PostgreSQL."
    )
    import_command.add_argument("batch_dir", type=Path)
    calculation_command = subcommands.add_parser(
        "calculate-preventivos",
        description="Calcula y publica el estado preventivo del ultimo lote.",
    )
    calculation_command.add_argument(
        "--full", action="store_true", help="Comparar sin reutilizar fases."
    )
    subcommands.add_parser(
        "run-next",
        description="Ejecuta el siguiente recalculo pendiente.",
    )
    subcommands.add_parser("work", description="Procesa recalculos continuamente.")
    subcommands.add_parser(
        "prepare-queries", description="Prepara consultas sin cambiar publicaciones."
    )
    arguments = parser.parse_args()

    if arguments.command is None:
        parser.print_help()
        return

    settings = get_worker_settings()
    if arguments.command == "prepare-queries":
        import json

        from allin_worker.query_models import prepare_queries

        print(json.dumps(prepare_queries(settings.database_url)))
    elif arguments.command == "import-batch":
        result = import_batch(arguments.batch_dir, settings.database_url)
        print(result.model_dump_json(indent=2))
    elif arguments.command == "calculate-preventivos":
        result = calculate_preventivos(settings.database_url, force_full=arguments.full)
        print(result.model_dump_json(indent=2))
    elif arguments.command == "run-next":
        result = run_next_job(settings.database_url)
        print(result.model_dump_json(indent=2) if result else "No hay recalculos pendientes.")
    elif arguments.command == "work":
        work(settings.database_url, source_root=settings.allin_source_batch_root)


if __name__ == "__main__":
    main()
