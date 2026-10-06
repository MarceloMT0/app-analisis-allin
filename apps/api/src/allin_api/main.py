from pathlib import Path

from allin_contracts import HealthResponse
from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from allin_api.config import get_settings
from allin_api.routes.analysis import router as analysis_router
from allin_api.routes.components import router as components_router
from allin_api.routes.excel_imports import router as excel_import_router
from allin_api.routes.ficha import router as ficha_router
from allin_api.routes.historical_life import router as historical_life_router
from allin_api.routes.panel import router as panel_router
from allin_api.routes.preventivos import router as preventivos_router
from allin_api.routes.projection import router as projection_router

app = FastAPI(title="appAllin API", version="0.1.0")
app.include_router(preventivos_router)
app.include_router(panel_router)
app.include_router(excel_import_router)
app.include_router(components_router)
app.include_router(ficha_router)
app.include_router(analysis_router)
app.include_router(historical_life_router)
app.include_router(projection_router)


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


register_web(app, Path(__file__).resolve().parents[3] / "web" / "dist")
