from datetime import datetime, timezone
from pathlib import Path

import pytest
from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.config import Config
from alembic.migration import MigrationContext
from sqlalchemy import event, inspect, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.assistant.models import Conversation
from app.database import Base, Job, Track, init_database, make_engine
from migrations.versions.v0001_initial import metadata as legacy_metadata


@pytest.fixture
def engine(settings):
    engine = make_engine(settings.database_url)
    # Exercise SQLite batch copies with foreign-key enforcement enabled.
    @event.listens_for(engine, "connect")
    def enable_foreign_keys(dbapi_connection, _):
        dbapi_connection.execute("PRAGMA foreign_keys=ON")
    try:
        yield engine
    finally:
        engine.dispose()


def seed_legacy(engine, mode="predict"):
    legacy_metadata.create_all(engine)
    with Session(engine) as db:
        job = Job(id="legacy", filename="legacy.mp4", pond="A", recorded_at=datetime.now(timezone.utc),
                  mode=mode, status="completed", source_path="original", details={"legacy": True})
        job.tracks = [Track(track_id="1", label="Unknown", width_mm=12.5)]
        db.add_all([job, Conversation(id="conversation", title="保留對話")])
        db.commit()


def assert_head(engine):
    with engine.connect() as connection:
        context = MigrationContext.configure(connection)
        assert context.get_current_revision() == "0003"
        assert compare_metadata(context, Base.metadata) == []
    inspector = inspect(engine)
    assert {check["name"] for check in inspector.get_check_constraints("jobs")} == {
        "ck_jobs_status", "ck_jobs_mode", "ck_jobs_water_policy", "ck_jobs_water_label"}
    assert {check["name"] for check in inspector.get_check_constraints("tracks")} == {"ck_tracks_label"}


def assert_records(engine):
    with Session(engine) as db:
        job = db.get(Job, "legacy")
        assert job.mode == "predict" and job.details == {"legacy": True}
        assert [(t.track_id, t.width_mm) for t in job.tracks] == [("1", 12.5)]
        assert db.get(Conversation, "conversation").title == "保留對話"


def test_fresh_schema_reaches_head(engine):
    init_database(engine)
    init_database(engine)
    assert_head(engine)


def test_legacy_stamp_and_round_trip_preserve_rows(engine):
    seed_legacy(engine)
    assert "alembic_version" not in inspect(engine).get_table_names()
    init_database(engine)
    assert_head(engine)
    assert_records(engine)
    config = Config(Path(__file__).resolve().parents[1] / "alembic.ini")
    with engine.connect() as connection:
        config.attributes["connection"] = connection
        command.downgrade(config, "0001")
    assert {"users", "auth_sessions"}.isdisjoint(inspect(engine).get_table_names())
    assert inspect(engine).get_check_constraints("jobs") == []
    assert_records(engine)
    init_database(engine)
    assert_head(engine)
    assert_records(engine)


def test_invalid_legacy_rows_survive_failed_upgrade(engine):
    seed_legacy(engine, mode="obsolete")
    with pytest.raises(RuntimeError, match=r"jobs\.mode contains 'obsolete'"):
        init_database(engine)
    with Session(engine) as db:
        job = db.get(Job, "legacy")
        assert job.mode == "obsolete" and len(job.tracks) == 1
        job.mode = "predict"
        db.commit()
    init_database(engine)
    assert_records(engine)


@pytest.mark.parametrize("table,column,value", [
    ("jobs", "status", "ready"), ("jobs", "mode", "new"),
    ("jobs", "water_policy", "ignore"), ("jobs", "water_label", "cloudy"),
    ("tracks", "label", "other"),
])
def test_checks_reject_invalid_writes(engine, table, column, value):
    seed_legacy(engine)
    init_database(engine)
    with pytest.raises(IntegrityError), engine.begin() as connection:
        connection.execute(text(f"UPDATE {table} SET {column} = :value"), {"value": value})
    assert_records(engine)
