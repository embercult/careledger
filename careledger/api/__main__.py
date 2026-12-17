"""python -m careledger.api — migrate, seed the two users, serve on port 8000.

Binds to 127.0.0.1 unless CARELEDGER_HOST says otherwise (0.0.0.0 inside a container)."""
import os


def bind_host() -> str:
    return os.environ.get("CARELEDGER_HOST") or "127.0.0.1"


def main() -> None:
    import uvicorn

    from careledger.api.app import create_app
    from careledger.db import make_engine, migrate
    from careledger.settings import load_settings
    from careledger.users import seed_users

    settings = load_settings()
    migrate(settings.database_url)
    engine = make_engine(settings.database_url)
    seed_users(engine, settings.seed_password)
    engine.dispose()
    uvicorn.run(create_app(settings), host=bind_host(), port=8000)


if __name__ == "__main__":
    main()
