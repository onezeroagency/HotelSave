"""Ad attribution on users + Postmark email_events table.

Additive only: nullable columns for first/last-touch attribution, GA client id,
signup IP/UA, first-verification timestamp, magic-link delivery observability
and bounce suppression; plus the email_events table the Postmark webhook
writes. Nothing existing changes shape.

Revision ID: c5d8f31a7e42
Revises: a9c4e17d52b3
Create Date: 2026-12-03
"""

import sqlalchemy as sa
from alembic import op

revision = "c5d8f31a7e42"
down_revision = "a9c4e17d52b3"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("users", sa.Column("attr_first", sa.JSON(), nullable=True))
    op.add_column("users", sa.Column("attr_last", sa.JSON(), nullable=True))
    op.add_column("users", sa.Column("ga_client_id", sa.String(length=64), nullable=True))
    op.add_column("users", sa.Column("signup_ip", sa.String(length=64), nullable=True))
    op.add_column("users", sa.Column("signup_user_agent", sa.String(length=512), nullable=True))
    op.add_column("users", sa.Column("attribution_updated_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("users", sa.Column("verified_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("users", sa.Column("last_magic_link_message_id", sa.String(length=64), nullable=True))
    op.add_column("users", sa.Column("last_magic_link_sent_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("users", sa.Column("email_suppressed_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("users", sa.Column("email_suppressed_reason", sa.String(length=32), nullable=True))

    op.create_table(
        "email_events",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("message_id", sa.String(length=64), nullable=True),
        sa.Column("record_type", sa.String(length=32), nullable=False),
        sa.Column("recipient_masked", sa.String(length=160), nullable=True),
        sa.Column("bounce_type", sa.String(length=64), nullable=True),
        sa.Column("description", sa.String(length=512), nullable=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("occurred_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_email_events_message_id", "email_events", ["message_id"])
    op.create_index("ix_email_events_user_id", "email_events", ["user_id"])


def downgrade() -> None:
    op.drop_index("ix_email_events_user_id", table_name="email_events")
    op.drop_index("ix_email_events_message_id", table_name="email_events")
    op.drop_table("email_events")
    for col in (
        "email_suppressed_reason", "email_suppressed_at", "last_magic_link_sent_at",
        "last_magic_link_message_id", "verified_at", "attribution_updated_at",
        "signup_user_agent", "signup_ip", "ga_client_id", "attr_last", "attr_first",
    ):
        op.drop_column("users", col)
