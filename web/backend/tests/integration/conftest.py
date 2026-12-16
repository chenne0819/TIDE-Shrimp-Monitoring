"""Opt-in tests on a fresh schema per test. Never fall back to the application URL."""
from dataclasses import replace
import os
from uuid import uuid4

import pytest
from sqlalchemy import create_engine
from sqlalchemy.engine import make_url
from sqlalchemy.schema import CreateSchema, DropSchema

from app.worker import QueueWorker


@pytest.fixture
def settings(settings):
    raw = os.getenv("TIDE_TEST_POSTGRES_URL")
    if not raw:
        pytest.skip("Set TIDE_TEST_POSTGRES_URL for the PostgreSQL integration suite")
    url = make_url(raw)
    if url.drivername != "postgresql+psycopg":
        pytest.fail("TIDE_TEST_POSTGRES_URL must use postgresql+psycopg")
    schema = f"test_{uuid4().hex}"
    admin = create_engine(url)
    with admin.begin() as db:
        db.execute(CreateSchema(schema))
    try:
        url = url.update_query_dict({"options": f"-csearch_path={schema} -cstatement_timeout=8000"})
        yield replace(settings, database_url=url.render_as_string(hide_password=False), max_upload_bytes=100_000)
    finally:
        with admin.begin() as db:
            db.execute(DropSchema(schema, cascade=True))
        admin.dispose()


@pytest.fixture
def worker(settings):
    instance = QueueWorker(settings)
    try:
        yield instance
    finally:
        instance.close()


@pytest.fixture
def other_worker(settings):
    instance = QueueWorker(settings)
    try:
        yield instance
    finally:
        instance.close()
