import json
from pathlib import Path

from fastapi.testclient import TestClient

from careledger.api.app import create_app
from careledger.api.openapi_export import export_schema

SCHEMA_PATH = Path("ui/src/api/openapi.json")


def _app(settings):
    return create_app(settings, manifest={})


def test_every_route_has_a_response_schema(settings):
    spec = _app(settings).openapi()
    missing = []
    for path, methods in spec["paths"].items():
        for method, op in methods.items():
            if path == "/api/logout":
                continue
            ok = [c for c in ("200", "201") if c in op["responses"]]
            content = op["responses"][ok[0]].get("content", {}) if ok else {}
            schema = (content.get("application/json") or content.get("image/png") or content.get("text/plain")
                      or {}).get("schema", {})
            if not ok or schema in ({}, None):
                missing.append(f"{method.upper()} {path}")
    assert missing == []


def test_value_view_has_page_size(settings):
    report_value = _app(settings).openapi()["components"]["schemas"]["ValueView"]["properties"]
    assert {"page_width_px", "page_height_px", "row_words", "bbox"} <= set(report_value)


def test_committed_schema_matches_app():
    current = json.loads(export_schema())
    committed = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
    assert committed == current, "API changed: run `uv run python -m careledger.api.openapi_export` and `npm run gen:api`"


def test_spa_fallback_serves_index(settings, tmp_path, monkeypatch):
    import careledger.api.app as app_module

    dist = tmp_path / "dist"
    (dist / "assets").mkdir(parents=True)
    (dist / "index.html").write_text("<html>spa</html>", encoding="utf-8")
    (dist / "assets" / "app.js").write_text("console.log(1)", encoding="utf-8")
    monkeypatch.setattr(app_module, "UI_DIST", dist)
    with TestClient(_app(settings)) as c:
        assert c.get("/review").text == "<html>spa</html>"
        assert c.get("/assets/app.js").text == "console.log(1)"
        assert c.get("/api/nope").status_code == 404


def test_generated_typescript_matches_schema(tmp_path):
    """schema.d.ts must be regenerated whenever openapi.json changes (npm run gen:api)."""
    import shutil
    import subprocess

    if shutil.which("npx") is None or not Path("ui/node_modules").exists():
        import pytest

        pytest.skip("Node dependencies not installed")
    out = tmp_path / "schema.d.ts"
    subprocess.run(f'npx openapi-typescript src/api/openapi.json -o "{out}"', cwd="ui", shell=True, check=True,
                   capture_output=True)
    assert out.read_text(encoding="utf-8") == Path("ui/src/api/schema.d.ts").read_text(encoding="utf-8"), \
        "run `npm run gen:api` in ui/"
