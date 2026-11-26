import asyncio
from pathlib import Path

import httpx
from allin_api.main import register_web
from fastapi import FastAPI


def test_ui_deep_links_do_not_mask_api_or_asset_errors(tmp_path: Path) -> None:
    (tmp_path / "index.html").write_text('<html lang="es">appAllin</html>')
    (tmp_path / "assets").mkdir()
    (tmp_path / "assets" / "app.js").write_text("const allin = true;")
    application = FastAPI()

    @application.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    register_web(application, tmp_path)

    async def verify() -> None:
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=application), base_url="http://test"
        ) as client:
            for path in ("/", "/app", "/app/ficha/vehiculos/QA-001", "/app/analisis/resumen"):
                response = await client.get(path)
                assert response.status_code == 200
                assert "text/html" in response.headers["content-type"]
                assert "appAllin" in response.text
            assert (await client.get("/health")).json() == {"status": "ok"}
            schema = await client.get("/openapi.json")
            assert schema.status_code == 200, schema.text
            assert set(schema.json()["paths"]) == {"/health"}
            assert (await client.get("/assets/app.js")).status_code == 200
            for path in ("/preventivos/no-existe", "/ficha/no-existe", "/assets/no-existe.js"):
                assert (await client.get(path)).status_code == 404

    asyncio.run(verify())
