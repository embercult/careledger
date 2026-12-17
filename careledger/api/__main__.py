"""python -m careledger.api — migrate, seed the two users, serve on 127.0.0.1:8000."""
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
uvicorn.run(create_app(settings), host="127.0.0.1", port=8000)
