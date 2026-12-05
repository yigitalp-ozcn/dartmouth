"""Postgres access. Use `with conn() as c: c.execute(sql, params)`; rows are dicts."""
from contextlib import contextmanager
from pathlib import Path

from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool

from .config import DATABASE_URL

_pool: ConnectionPool | None = None


def pool() -> ConnectionPool:
    global _pool
    if _pool is None:
        _pool = ConnectionPool(DATABASE_URL, min_size=1, max_size=10,
                               kwargs={"row_factory": dict_row, "autocommit": True}, open=True)
    return _pool


@contextmanager
def conn():
    with pool().connection() as c:
        yield c


def init_schema() -> None:
    sql = (Path(__file__).parent / "schema.sql").read_text(encoding="utf-8")
    with conn() as c:
        c.execute(sql)


def fetchall(sql: str, params=None) -> list[dict]:
    with conn() as c:
        return c.execute(sql, params or {}).fetchall()


def fetchone(sql: str, params=None) -> dict | None:
    with conn() as c:
        return c.execute(sql, params or {}).fetchone()
