import logging
from pathlib import Path

from allin_contracts import HealthResponse
from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from allin_api.analysis_panel import router as analysis_panel_router
from allin_api.auth import OfficeAccessMiddleware
from allin_api.auth import router as auth_router
from allin_api.config import get_settings
from allin_api.dashboard_extended import router as dashboard_extended_router
from allin_api.office_status import router as office_router
from allin_api.performance import AllinGZipMiddleware, PerformanceMiddleware
from allin_api.routes.alerts import router as alerts_router
from allin_api.routes.analysis import router as analysis_router
from allin_api.routes.compatibility import router as compatibility_router
from allin_api.routes.compatibility import technical_router
from allin_api.routes.component_plan import router as component_plan_router
from allin_api.routes.component_workspace import router as workspace_router
from allin_api.routes.components import router as components_router
from allin_api.routes.excel_imports import router as excel_import_router
from allin_api.routes.ficha import router as ficha_router
from allin_api.routes.historical_life import router as historical_life_router
from allin_api.routes.interventions import router as interventions_router
from allin_api.routes.liquid_consumption import router as liquid_consumption_router
from allin_api.routes.mileage import router as mileage_router
from allin_api.routes.panel import router as panel_router
from allin_api.routes.preventivos import router as preventivos_router
from allin_api.routes.projection import router as projection_router
from allin_api.routes.publications import router as publication_router
from allin_api.routes.stock import router as stock_router

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(levelname)s %(message)s")

app = FastAPI(title="appAllin API", version="0.1.0")
app.add_middleware(AllinGZipMiddleware, minimum_size=1024, compresslevel=5)
app.add_middleware(PerformanceMiddleware)
app.add_middleware(OfficeAccessMiddleware)

app.include_router(alerts_router)
app.include_router(auth_router)
app.include_router(office_router)
app.include_router(preventivos_router)
app.include_router(panel_router)
app.include_router(excel_import_router)
app.include_router(compatibility_router)
app.include_router(technical_router)
app.include_router(workspace_router)
app.include_router(component_plan_router)
app.include_router(components_router)
app.include_router(ficha_router)
app.include_router(interventions_router)
app.include_router(liquid_consumption_router)
app.include_router(analysis_router)

app.include_router(analysis_panel_router)
app.include_router(dashboard_extended_router)
app.include_router(mileage_router)
app.include_router(historical_life_router)
app.include_router(projection_router)
app.include_router(publication_router)
app.include_router(stock_router)


@app.get("/health", response_model=HealthResponse, tags=["system"])
def health() -> HealthResponse:
    settings = get_settings()
    return HealthResponse(service="allin-api", environment=settings.app_env)


# API and web share one local origin; no permissive CORS is needed.
def register_web(application: FastAPI, directory: Path) -> None:
    if not directory.is_dir():
        return

    @application.get("/app", include_in_schema=False)
    @application.get("/app/{path:path}", include_in_schema=False)
    def web_workspace(path: str = "") -> FileResponse:
        # Only the UI namespace falls back to the SPA entry point.
        return FileResponse(directory / "index.html")

    application.mount("/", StaticFiles(directory=directory, html=True), name="web")


register_web(
    app, get_settings().allin_web_root or Path(__file__).resolve().parents[3] / "web" / "dist"
)
