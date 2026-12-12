"""Enforce the stored job and track categories, including historical predict jobs."""
import sqlalchemy as sa
from alembic import op


revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None

CHECKS = {
    "jobs": {
        "status": "status IN ('queued', 'processing', 'completed', 'stopped', 'failed')",
        "mode": "mode IN ('general', 'head_tail', 'predict')",
        "water_policy": "water_policy IN ('stop', 'report')",
        "water_label": "water_label IS NULL OR water_label IN ('clear', 'turbid')",
    },
    "tracks": {"label": "label IN ('Male', 'Female', 'Unknown')"},
}


def upgrade():
    connection = op.get_bind()
    for table, checks in CHECKS.items():
        for column, condition in checks.items():
            invalid = connection.execute(sa.text(
                f"SELECT {column} FROM {table} WHERE NOT ({condition}) LIMIT 1"
            )).first()
            if invalid:
                raise RuntimeError(f"Cannot upgrade to 0002: {table}.{column} contains {invalid[0]!r}. "
                                   "Correct the existing rows and retry the migration.")

    for table, checks in CHECKS.items():
        with op.batch_alter_table(table) as batch:
            for column, condition in checks.items():
                batch.create_check_constraint(f"ck_{table}_{column}", condition)


def downgrade():
    for table, checks in reversed(CHECKS.items()):
        with op.batch_alter_table(table) as batch:
            for column in checks:
                batch.drop_constraint(f"ck_{table}_{column}", type_="check")
