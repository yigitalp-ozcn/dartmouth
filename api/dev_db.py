"""Local dev only: start an embedded Postgres 16 (pgserver) on 127.0.0.1:65200 and
create the `postclick` database. Prod (Coolify) uses the postgres:16 service instead.
Run: uv run python dev_db.py"""
from pathlib import Path
import pgserver

data = Path(__file__).resolve().parents[1] / ".pgdata"
srv = pgserver.get_server(str(data), cleanup_mode=None)
exists = srv.psql("SELECT 1 FROM pg_database WHERE datname='postclick';")
if "1 row" not in exists:
    srv.psql("CREATE DATABASE postclick;")
print(srv.get_uri().rsplit("/", 1)[0] + "/postclick")
