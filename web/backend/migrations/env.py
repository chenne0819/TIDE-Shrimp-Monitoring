from alembic import context

from app.assistant import models  # noqa: F401  Register assistant tables for autogeneration.
from app.config import Settings
from app.database import Base, make_engine


def migrate(connection):
    sqlite = connection.dialect.name == "sqlite"
    # Rebuilding a referenced table with foreign keys enabled cascades deletes.
    # Restore the original setting after the atomic copy/check transaction.
    foreign_keys = False
    if sqlite:
        foreign_keys = connection.exec_driver_sql("PRAGMA foreign_keys").scalar()
        connection.exec_driver_sql("PRAGMA foreign_keys=OFF")
        connection.commit()
    try:
        with connection.begin():
            if sqlite:
                connection.exec_driver_sql("BEGIN IMMEDIATE")
            else:
                # The API and queue workers can start at the same time.
                connection.exec_driver_sql("SELECT pg_advisory_xact_lock(741708130225)")
            context.configure(connection=connection, target_metadata=Base.metadata,
                              render_as_batch=sqlite, transactional_ddl=True)
            context.run_migrations()
            if foreign_keys and connection.exec_driver_sql("PRAGMA foreign_key_check").first():
                raise RuntimeError("Foreign key validation failed during the SQLite schema migration.")
    finally:
        if foreign_keys:
            connection.exec_driver_sql("PRAGMA foreign_keys=ON")
            connection.commit()


if context.is_offline_mode():
    raise RuntimeError("Schema upgrades require a connection to inspect legacy tables and validate existing rows.")

connection = context.config.attributes.get("connection")
if connection is not None:
    migrate(connection)
else:
    engine = make_engine(Settings.from_env().database_url)
    try:
        with engine.connect() as connection:
            migrate(connection)
    finally:
        engine.dispose()
