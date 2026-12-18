"""Static checks of the Docker files (decision 068): they cannot be run on the dev machine until Docker Desktop's
engine starts, so these pin what can be checked without it."""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def test_api_binds_where_it_is_told(monkeypatch):
    from careledger.api.__main__ import bind_host

    monkeypatch.delenv("CARELEDGER_HOST", raising=False)
    assert bind_host() == "127.0.0.1"  # local runs stay private by default
    monkeypatch.setenv("CARELEDGER_HOST", "0.0.0.0")
    assert bind_host() == "0.0.0.0"  # inside a container


def test_compose_file_is_consistent():
    compose = (ROOT / "compose.yaml").read_text(encoding="utf-8")
    for service in ("postgres:", "migrate:", "api:", "worker:"):
        assert f"\n  {service}" in compose, service
    assert "image: postgres:16" in compose and "service_completed_successfully" in compose
    settings_py = (ROOT / "careledger" / "settings.py").read_text(encoding="utf-8")
    for var in set(re.findall(r"_require\(\"([A-Z_]+)\"\)", settings_py)):
        assert var in compose, f"{var} is required by settings.py but not passed by compose.yaml"
    assert "CARELEDGER_DEMO" in compose and "CARELEDGER_HOST" in compose


def test_secrets_and_private_data_stay_out_of_the_image():
    ignore = (ROOT / ".dockerignore").read_text(encoding="utf-8").split()
    for path in (".env", "data/raw", "var", "spike/out", ".superpowers", "ui/node_modules"):
        assert path in ignore, path


def test_every_third_party_import_is_a_runtime_dependency():
    # The first Docker run failed on `import httpx`: it was only a dev dependency, which the image leaves out.
    import ast
    import sys
    import tomllib
    from importlib.metadata import packages_distributions

    def norm(n):
        return re.sub(r"[-_.]+", "-", n).lower()

    deps = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]["dependencies"]
    declared = {norm(re.split(r"[\[<>=!~ ]", d)[0]) for d in deps}
    dists = packages_distributions()
    missing = {}
    for path in (ROOT / "careledger").rglob("*.py"):
        if path.name == "devdb.py":
            continue  # pgserver: the local dev database, never used in the image
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            names = [a.name for a in node.names] if isinstance(node, ast.Import) else \
                [node.module] if isinstance(node, ast.ImportFrom) and node.module and not node.level else []
            for top in {n.split(".")[0] for n in names}:
                if top == "careledger" or top in sys.stdlib_module_names:
                    continue
                if not {norm(d) for d in dists.get(top, [top])} & declared:
                    missing.setdefault(top, path.name)
    assert missing == {}


def test_compose_passes_only_listed_secrets():
    compose = (ROOT / "compose.yaml").read_text(encoding="utf-8")
    assert "env_file" not in compose  # every variable is listed by name, so .env's other keys stay out
    assert "HF_TOKEN" not in compose
    for var in ("WHATSAPP_APP_SECRET", "WHATSAPP_VERIFY_TOKEN"):
        assert var in compose, var
