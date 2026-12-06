"""Shared test setup: the schema is applied once per run (new columns exist before any test writes), and the
in-process /collect rate limiter is reset per test so suites stay independent."""
import os

import pytest

# the CAPI sender runs only where a test calls it (no background worker racing the assertions)
os.environ.setdefault("CAPI_DISABLED", "1")


@pytest.fixture(scope="session", autouse=True)
def _schema():
    from app.db import init_schema
    init_schema()


@pytest.fixture(autouse=True)
def _reset_collect_rate_limit():
    from app.auth import limiter
    from app.collect.routes import rate_limiter
    rate_limiter.reset()
    limiter.reset()
    yield
