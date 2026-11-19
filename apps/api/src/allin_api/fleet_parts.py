"""Small immutable fleet index; no raw ERP reads or per-vehicle queries."""

from allin_core.component_fleet_sheet import search_component_fleet_index
from allin_persistence.performance_models import PublishedQueryData
from allin_persistence.published_queries import get_payload, identity, query_rows

from allin_api.compiled_read_cache import CompiledReadCache

_cache = CompiledReadCache(capacity=2)


def published_parts_index(session, run, fallback):
    ready = bool(get_payload(session, run.id, "ready"))
    available = bool(get_payload(session, run.id, "ficha-code-usage-ready"))

    def build():
        if ready:
            index = [
                row.payload
                for row in session.scalars(
                    query_rows(run.id, "ficha-index").order_by(PublishedQueryData.identity)
                )
            ]
            options = {
                row.identity: row.payload.get("codes", [])
                for row in session.scalars(query_rows(run.id, "ficha-code-options"))
            }
            codes = {
                (row["component"], row["system"]): options.get(
                    identity(row["component"], row["system"]), []
                )
                for row in index
            }
        else:
            from allin_core.component_fleet_sheet import build_component_fleet_index

            sources = fallback()
            index, legacy_codes = build_component_fleet_index(sources), {}
            for source in sources:
                for item in source.get("sheet", {}).get("components", []):
                    legacy_codes.setdefault(
                        identity(item["component"], item["system"]), set()
                    ).update(
                        [
                            *item.get("catalog_codes", []),
                            *item.get("plan_codes", []),
                            *item.get("last_codes", []),
                        ]
                    )
            codes = {
                (row["component"], row["system"]): legacy_codes.get(
                    identity(row["component"], row["system"]), set()
                )
                for row in index
            }
        return index, codes, available

    return _cache.get((session.get_bind(), run.id, ready, available), build)


def search_parts(session, run, fallback, query, systems):
    index, codes, available = published_parts_index(session, run, fallback)
    return (
        search_component_fleet_index(index, query, systems, codes),
        sorted({row["system"] for row in index if row["system"]}),
        available,
    )
