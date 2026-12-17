"""python -m careledger.api.openapi_export [path] — write the API's OpenAPI schema (default ui/src/api/openapi.json)
for `npm run gen:api`. Building the schema needs no database."""
from __future__ import annotations

import json
import sys
from pathlib import Path

DEFAULT = Path("ui/src/api/openapi.json")


def export_schema() -> str:
    from careledger.api.app import create_app
    from careledger.settings import Settings

    settings = Settings(database_url="postgresql+psycopg://schema-export@localhost/none", data_dir=Path("var"),
                        qr_secret=b"x" * 32, session_secret="schema-export", seed_password="x")
    return json.dumps(create_app(settings, manifest={}).openapi(), indent=1, sort_keys=True, ensure_ascii=False) + "\n"


def main(argv: list[str]) -> None:
    path = Path(argv[0]) if argv else DEFAULT
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(export_schema(), encoding="utf-8")
    print("wrote", path)


if __name__ == "__main__":
    main(sys.argv[1:])
