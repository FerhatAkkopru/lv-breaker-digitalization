"""Integration tests run against a real PostgreSQL database.

Set TEST_DATABASE_URL to a database that may be wiped, e.g.
    postgresql+psycopg://lvapp:<password>@127.0.0.1:5432/lvapp_test
Without it these tests are skipped, so the unit tests still run anywhere.
"""

import os

import pytest
from sqlalchemy import text

from app.adapters.outbound.persistence.database import create_database_engine
from app.adapters.outbound.persistence.tables import metadata

TEST_DATABASE_URL = os.environ.get("TEST_DATABASE_URL")


@pytest.fixture(scope="session")
def engine():
    if not TEST_DATABASE_URL:
        pytest.skip("TEST_DATABASE_URL is not set")
    engine = create_database_engine(TEST_DATABASE_URL)
    metadata.drop_all(engine)
    metadata.create_all(engine)
    yield engine
    metadata.drop_all(engine)
    engine.dispose()


@pytest.fixture(autouse=True)
def clean_tables(request):
    if "engine" not in request.fixturenames:
        yield
        return
    engine = request.getfixturevalue("engine")
    yield
    with engine.begin() as conn:
        conn.execute(text("TRUNCATE orders CASCADE"))
