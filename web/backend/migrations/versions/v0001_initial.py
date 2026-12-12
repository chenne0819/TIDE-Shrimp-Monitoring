"""Baseline schema used by the original create_all bootstrap."""
import sqlalchemy as sa
from alembic import op


revision = "0001"
down_revision = None
branch_labels = None
depends_on = None

# Frozen at revision 0001. Defaults in the original ORM were client-side.
metadata = sa.MetaData()

sa.Table(
    "assistant_conversations", metadata,
    sa.Column("id", sa.String(length=36), primary_key=True),
    sa.Column("title", sa.String(length=100), nullable=False),
    sa.Column("demo", sa.Boolean(), nullable=False, index=True),
    sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, index=True),
    sa.Column("active_message_id", sa.String(length=36)),
)

sa.Table(
    "jobs", metadata,
    sa.Column("id", sa.String(length=36), primary_key=True),
    sa.Column("filename", sa.String(length=255), nullable=False),
    sa.Column("pond", sa.String(length=80), nullable=False, index=True),
    sa.Column("recorded_at", sa.DateTime(timezone=True), nullable=False, index=True),
    sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, index=True),
    sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    sa.Column("status", sa.String(length=20), nullable=False, index=True),
    sa.Column("progress", sa.Integer(), nullable=False),
    sa.Column("mode", sa.String(length=20), nullable=False),
    sa.Column("water_policy", sa.String(length=12), nullable=False),
    sa.Column("max_frames", sa.Integer()),
    sa.Column("source_path", sa.String(length=500), nullable=False),
    sa.Column("source_browser_path", sa.String(length=500)),
    sa.Column("result_path", sa.String(length=500)),
    sa.Column("thumbnail_path", sa.String(length=500)),
    sa.Column("water_label", sa.String(length=16)),
    sa.Column("water_confidence", sa.Float()),
    sa.Column("shrimp_count", sa.Integer(), nullable=False),
    sa.Column("avg_length_mm", sa.Float()),
    sa.Column("avg_width_mm", sa.Float()),
    sa.Column("avg_weight_g", sa.Float()),
    sa.Column("processed_frames", sa.Integer(), nullable=False),
    sa.Column("error", sa.Text()),
    sa.Column("details", sa.JSON(), nullable=False),
    sa.Column("artifacts", sa.JSON(), nullable=False),
    sa.Column("worker_id", sa.String(length=100), index=True),
    sa.Column("lease_until", sa.DateTime(timezone=True), index=True),
    sa.Column("attempts", sa.Integer(), nullable=False),
    sa.Column("ingest_key", sa.String(length=64), unique=True),
)

sa.Table(
    "workers", metadata,
    sa.Column("id", sa.String(length=100), primary_key=True),
    sa.Column("heartbeat_at", sa.DateTime(timezone=True), nullable=False),
    sa.Column("status", sa.String(length=20), nullable=False),
    sa.Column("current_job_id", sa.String(length=36)),
)

sa.Table(
    "assistant_messages", metadata,
    sa.Column("id", sa.String(length=36), primary_key=True),
    sa.Column("conversation_id", sa.String(length=36), sa.ForeignKey("assistant_conversations.id"), nullable=False, index=True),
    sa.Column("request_id", sa.String(length=36), nullable=False),
    sa.Column("position", sa.Integer(), nullable=False),
    sa.Column("role", sa.String(length=12), nullable=False),
    sa.Column("content", sa.Text(), nullable=False),
    sa.Column("status", sa.String(length=20), nullable=False, index=True),
    sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    sa.Column("board", sa.JSON()),
    sa.Column("followups", sa.JSON(), nullable=False),
    sa.Column("error", sa.String(length=400)),
    sa.UniqueConstraint("conversation_id", "request_id", "role"),
)

sa.Table(
    "tracks", metadata,
    sa.Column("id", sa.Integer(), primary_key=True),
    sa.Column("job_id", sa.String(length=36), sa.ForeignKey("jobs.id", ondelete="CASCADE"), nullable=False, index=True),
    sa.Column("track_id", sa.String(length=80), nullable=False),
    sa.Column("label", sa.String(length=12), nullable=False),
    sa.Column("observations", sa.Integer(), nullable=False),
    sa.Column("length_mm", sa.Float()),
    sa.Column("width_mm", sa.Float()),
    sa.Column("weight_g", sa.Float()),
    sa.UniqueConstraint("job_id", "track_id"),
)

sa.Table(
    "assistant_activity", metadata,
    sa.Column("id", sa.String(length=36), primary_key=True),
    sa.Column("message_id", sa.String(length=36), sa.ForeignKey("assistant_messages.id"), nullable=False, index=True),
    sa.Column("position", sa.Integer(), nullable=False),
    sa.Column("kind", sa.String(length=12), nullable=False),
    sa.Column("label", sa.String(length=80), nullable=False),
    sa.Column("status", sa.String(length=12), nullable=False),
    sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
    sa.Column("finished_at", sa.DateTime(timezone=True)),
    sa.Column("detail", sa.String(length=600), nullable=False),
    sa.Column("metadata", sa.JSON(), nullable=False),
    sa.UniqueConstraint("message_id", "kind"),
)

sa.Table(
    "assistant_results", metadata,
    sa.Column("message_id", sa.String(length=36), sa.ForeignKey("assistant_messages.id"), primary_key=True),
    sa.Column("facts", sa.JSON(), nullable=False),
    sa.Column("plan", sa.JSON()),
    sa.Column("presentation", sa.String(length=10), nullable=False),
)


def upgrade():
    # Existing create_all tables already have this schema. Create only missing
    # tables (older worker-only databases), then Alembic stamps revision 0001.
    metadata.create_all(op.get_bind(), checkfirst=True)


def downgrade():
    metadata.drop_all(op.get_bind())
