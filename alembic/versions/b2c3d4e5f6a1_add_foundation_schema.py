"""add foundation schema (auth, categories, audit, uploads, recommendations)

Revision ID: b2c3d4e5f6a1
Revises: a1b2c3d4e5f6
Create Date: 2026-08-05 14:00:00.000000

This migration is additive and idempotent: it extends the existing tables
with new columns and creates the tables required by the auth, category,
recommendation, upload, session and audit modules. Every operation is guarded
by an introspection check so the migration is safe to run on a populated
database without losing data.
"""

from collections.abc import Sequence
from typing import Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy import inspect

# revision identifiers, used by Alembic.
revision: str = "b2c3d4e5f6a1"
down_revision: Union[str, Sequence[str], None] = "a1b2c3d4e5f6"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _table_exists(conn, table: str) -> bool:
    """Return True if the given table exists in the database."""
    return inspect(conn).has_table(table)


def _column_exists(conn, table: str, column: str) -> bool:
    """Return True if the given column exists in the table."""
    return column in {c["name"] for c in inspect(conn).get_columns(table)}


def _index_exists(conn, table: str, index: str) -> bool:
    """Return True if the given index exists on the table."""
    return index in {i["name"] for i in inspect(conn).get_indexes(table)}


def upgrade() -> None:
    """Apply the foundation schema additions."""
    conn = op.get_bind()

    # ---------------------------------------------------------------
    # users - auth & audit columns (additive; existing rows preserved)
    # ---------------------------------------------------------------
    if not _column_exists(conn, "users", "role"):
        op.add_column(
            "users",
            sa.Column(
                "role",
                sa.String(20),
                server_default="user",
                nullable=False,
            ),
        )
    if not _column_exists(conn, "users", "is_active"):
        op.add_column(
            "users",
            sa.Column(
                "is_active",
                sa.Boolean(),
                server_default=sa.text("true"),
                nullable=False,
            ),
        )
    if not _column_exists(conn, "users", "is_email_verified"):
        op.add_column(
            "users",
            sa.Column(
                "is_email_verified",
                sa.Boolean(),
                server_default=sa.text("false"),
                nullable=False,
            ),
        )
    if not _column_exists(conn, "users", "avatar_url"):
        op.add_column("users", sa.Column("avatar_url", sa.String(500), nullable=True))
    if not _column_exists(conn, "users", "created_at"):
        op.add_column(
            "users",
            sa.Column(
                "created_at",
                sa.DateTime(timezone=True),
                server_default=sa.text("now()"),
                nullable=False,
            ),
        )
    if not _column_exists(conn, "users", "updated_at"):
        op.add_column(
            "users",
            sa.Column(
                "updated_at",
                sa.DateTime(timezone=True),
                server_default=sa.text("now()"),
                nullable=False,
            ),
        )
    if not _index_exists(conn, "users", "ix_users_role"):
        op.create_index("ix_users_role", "users", ["role"])

    # ---------------------------------------------------------------
    # categories - new table (system + user-defined)
    # ---------------------------------------------------------------
    if not _table_exists(conn, "categories"):
        op.create_table(
            "categories",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("name", sa.String(100), nullable=False),
            sa.Column("category_type", sa.String(20), nullable=False),
            sa.Column("icon", sa.String(100), nullable=True),
            sa.Column("color", sa.String(20), nullable=True),
            sa.Column(
                "is_system",
                sa.Boolean(),
                server_default=sa.text("false"),
                nullable=False,
            ),
            sa.Column(
                "user_id",
                sa.Integer(),
                sa.ForeignKey("users.id", ondelete="CASCADE"),
                nullable=True,
            ),
            sa.Column(
                "created_at",
                sa.DateTime(timezone=True),
                server_default=sa.text("now()"),
                nullable=False,
            ),
            sa.UniqueConstraint("user_id", "name", name="uq_categories_user_name"),
        )
    if not _index_exists(conn, "categories", "ix_categories_id"):
        op.create_index("ix_categories_id", "categories", ["id"])
    if not _index_exists(conn, "categories", "ix_categories_user_id"):
        op.create_index("ix_categories_user_id", "categories", ["user_id"])

    # ---------------------------------------------------------------
    # transactions - new columns + FK to categories
    # ---------------------------------------------------------------
    if not _column_exists(conn, "transactions", "category_id"):
        op.add_column(
            "transactions", sa.Column("category_id", sa.Integer(), nullable=True)
        )
        op.create_foreign_key(
            "fk_transactions_category_id",
            "transactions",
            "categories",
            ["category_id"],
            ["id"],
            ondelete="SET NULL",
        )
    if not _column_exists(conn, "transactions", "currency"):
        op.add_column(
            "transactions",
            sa.Column(
                "currency",
                sa.String(10),
                server_default="UZS",
                nullable=False,
            ),
        )
    if not _column_exists(conn, "transactions", "description"):
        op.add_column(
            "transactions", sa.Column("description", sa.Text(), nullable=True)
        )
    if not _column_exists(conn, "transactions", "source"):
        op.add_column(
            "transactions",
            sa.Column(
                "source",
                sa.String(20),
                server_default="manual",
                nullable=False,
            ),
        )
    if not _column_exists(conn, "transactions", "updated_at"):
        op.add_column(
            "transactions",
            sa.Column(
                "updated_at",
                sa.DateTime(timezone=True),
                server_default=sa.text("now()"),
                nullable=False,
            ),
        )
    # Indexes to match the model and dashboard query patterns.
    for name, columns in [
        ("ix_transactions_user_id", ["user_id"]),
        ("ix_transactions_category_id", ["category_id"]),
        ("ix_transactions_transaction_date", ["transaction_date"]),
        ("ix_transactions_user_date", ["user_id", "transaction_date"]),
    ]:
        if not _index_exists(conn, "transactions", name):
            op.create_index(name, "transactions", columns)

    # ---------------------------------------------------------------
    # credit_scores - explanation & model metadata columns
    # ---------------------------------------------------------------
    if not _column_exists(conn, "credit_scores", "explanation"):
        op.add_column("credit_scores", sa.Column("explanation", sa.Text(), nullable=True))
    if not _column_exists(conn, "credit_scores", "model_version"):
        op.add_column(
            "credit_scores", sa.Column("model_version", sa.String(50), nullable=True)
        )
    if not _column_exists(conn, "credit_scores", "score_date"):
        op.add_column("credit_scores", sa.Column("score_date", sa.Date(), nullable=True))
    if not _index_exists(conn, "credit_scores", "ix_credit_scores_user_id"):
        op.create_index("ix_credit_scores_user_id", "credit_scores", ["user_id"])

    # ---------------------------------------------------------------
    # recommendations - new table
    # ---------------------------------------------------------------
    if not _table_exists(conn, "recommendations"):
        op.create_table(
            "recommendations",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column(
                "user_id",
                sa.Integer(),
                sa.ForeignKey("users.id", ondelete="CASCADE"),
                nullable=False,
            ),
            sa.Column("title", sa.String(255), nullable=False),
            sa.Column("description", sa.Text(), nullable=False),
            sa.Column("recommendation_type", sa.String(50), nullable=False),
            sa.Column("priority", sa.String(20), server_default="medium", nullable=False),
            sa.Column("potential_impact", sa.Numeric(12, 2), nullable=True),
            sa.Column("estimated_score_improvement", sa.Integer(), nullable=True),
            sa.Column(
                "is_read",
                sa.Boolean(),
                server_default=sa.text("false"),
                nullable=False,
            ),
            sa.Column(
                "is_applied",
                sa.Boolean(),
                server_default=sa.text("false"),
                nullable=False,
            ),
            sa.Column(
                "created_at",
                sa.DateTime(timezone=True),
                server_default=sa.text("now()"),
                nullable=False,
            ),
        )
    for name, columns in [
        ("ix_recommendations_id", ["id"]),
        ("ix_recommendations_user_id", ["user_id"]),
    ]:
        if not _index_exists(conn, "recommendations", name):
            op.create_index(name, "recommendations", columns)

    # ---------------------------------------------------------------
    # uploaded_files - new table
    # ---------------------------------------------------------------
    if not _table_exists(conn, "uploaded_files"):
        op.create_table(
            "uploaded_files",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column(
                "user_id",
                sa.Integer(),
                sa.ForeignKey("users.id", ondelete="CASCADE"),
                nullable=False,
            ),
            sa.Column("original_filename", sa.String(255), nullable=False),
            sa.Column("stored_filename", sa.String(255), nullable=False),
            sa.Column("file_path", sa.String(500), nullable=False),
            sa.Column("file_type", sa.String(20), server_default="csv", nullable=False),
            sa.Column("file_size", sa.BigInteger(), server_default="0", nullable=False),
            sa.Column(
                "status",
                sa.String(20),
                server_default="pending",
                nullable=False,
            ),
            sa.Column("total_rows", sa.Integer(), server_default="0", nullable=False),
            sa.Column("imported_rows", sa.Integer(), server_default="0", nullable=False),
            sa.Column("error_rows", sa.Integer(), server_default="0", nullable=False),
            sa.Column("error_message", sa.Text(), nullable=True),
            sa.Column(
                "created_at",
                sa.DateTime(timezone=True),
                server_default=sa.text("now()"),
                nullable=False,
            ),
        )
    for name, columns in [
        ("ix_uploaded_files_id", ["id"]),
        ("ix_uploaded_files_user_id", ["user_id"]),
    ]:
        if not _index_exists(conn, "uploaded_files", name):
            op.create_index(name, "uploaded_files", columns)

    # ---------------------------------------------------------------
    # refresh_tokens - new table
    # ---------------------------------------------------------------
    if not _table_exists(conn, "refresh_tokens"):
        op.create_table(
            "refresh_tokens",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column(
                "user_id",
                sa.Integer(),
                sa.ForeignKey("users.id", ondelete="CASCADE"),
                nullable=False,
            ),
            sa.Column("token_hash", sa.String(255), nullable=False, unique=True),
            sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("replaced_by", sa.Integer(), nullable=True),
            sa.Column(
                "created_at",
                sa.DateTime(timezone=True),
                server_default=sa.text("now()"),
                nullable=False,
            ),
        )
    for name, columns in [
        ("ix_refresh_tokens_id", ["id"]),
        ("ix_refresh_tokens_user_id", ["user_id"]),
        ("ix_refresh_tokens_token_hash", ["token_hash"]),
    ]:
        if not _index_exists(conn, "refresh_tokens", name):
            op.create_index(name, "refresh_tokens", columns)

    # ---------------------------------------------------------------
    # sessions - new table
    # ---------------------------------------------------------------
    if not _table_exists(conn, "sessions"):
        op.create_table(
            "sessions",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column(
                "user_id",
                sa.Integer(),
                sa.ForeignKey("users.id", ondelete="CASCADE"),
                nullable=False,
            ),
            sa.Column(
                "refresh_token_id",
                sa.Integer(),
                sa.ForeignKey("refresh_tokens.id", ondelete="SET NULL"),
                nullable=True,
            ),
            sa.Column("ip_address", sa.String(45), nullable=True),
            sa.Column("user_agent", sa.String(255), nullable=True),
            sa.Column(
                "created_at",
                sa.DateTime(timezone=True),
                server_default=sa.text("now()"),
                nullable=False,
            ),
            sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        )
    for name, columns in [
        ("ix_sessions_id", ["id"]),
        ("ix_sessions_user_id", ["user_id"]),
    ]:
        if not _index_exists(conn, "sessions", name):
            op.create_index(name, "sessions", columns)

    # ---------------------------------------------------------------
    # audit_logs - new table
    # ---------------------------------------------------------------
    if not _table_exists(conn, "audit_logs"):
        op.create_table(
            "audit_logs",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column(
                "user_id",
                sa.Integer(),
                sa.ForeignKey("users.id", ondelete="SET NULL"),
                nullable=True,
            ),
            sa.Column("action", sa.String(100), nullable=False),
            sa.Column("entity_type", sa.String(100), nullable=True),
            sa.Column("entity_id", sa.Integer(), nullable=True),
            sa.Column("ip_address", sa.String(45), nullable=True),
            sa.Column("user_agent", sa.String(255), nullable=True),
            sa.Column("details", sa.JSON(), nullable=True),
            sa.Column(
                "created_at",
                sa.DateTime(timezone=True),
                server_default=sa.text("now()"),
                nullable=False,
            ),
        )
    for name, columns in [
        ("ix_audit_logs_id", ["id"]),
        ("ix_audit_logs_user_id", ["user_id"]),
        ("ix_audit_logs_action", ["action"]),
    ]:
        if not _index_exists(conn, "audit_logs", name):
            op.create_index(name, "audit_logs", columns)


def downgrade() -> None:
    """Reverse the foundation schema additions (reverse dependency order)."""
    op.drop_index("ix_audit_logs_action", table_name="audit_logs", if_exists=True)
    op.drop_index("ix_audit_logs_user_id", table_name="audit_logs", if_exists=True)
    op.drop_index("ix_audit_logs_id", table_name="audit_logs", if_exists=True)
    op.drop_table("audit_logs")

    op.drop_index("ix_sessions_user_id", table_name="sessions", if_exists=True)
    op.drop_index("ix_sessions_id", table_name="sessions", if_exists=True)
    op.drop_table("sessions")

    op.drop_index(
        "ix_refresh_tokens_token_hash", table_name="refresh_tokens", if_exists=True
    )
    op.drop_index("ix_refresh_tokens_user_id", table_name="refresh_tokens", if_exists=True)
    op.drop_index("ix_refresh_tokens_id", table_name="refresh_tokens", if_exists=True)
    op.drop_table("refresh_tokens")

    op.drop_index("ix_uploaded_files_user_id", table_name="uploaded_files", if_exists=True)
    op.drop_index("ix_uploaded_files_id", table_name="uploaded_files", if_exists=True)
    op.drop_table("uploaded_files")

    op.drop_index("ix_recommendations_user_id", table_name="recommendations", if_exists=True)
    op.drop_index("ix_recommendations_id", table_name="recommendations", if_exists=True)
    op.drop_table("recommendations")

    op.drop_index("ix_credit_scores_user_id", table_name="credit_scores", if_exists=True)
    op.drop_column("credit_scores", "score_date")
    op.drop_column("credit_scores", "model_version")
    op.drop_column("credit_scores", "explanation")

    op.drop_constraint("fk_transactions_category_id", "transactions", type_="foreignkey")
    op.drop_index("ix_transactions_user_date", table_name="transactions", if_exists=True)
    op.drop_index(
        "ix_transactions_transaction_date", table_name="transactions", if_exists=True
    )
    op.drop_index("ix_transactions_category_id", table_name="transactions", if_exists=True)
    op.drop_index("ix_transactions_user_id", table_name="transactions", if_exists=True)
    op.drop_column("transactions", "updated_at")
    op.drop_column("transactions", "source")
    op.drop_column("transactions", "description")
    op.drop_column("transactions", "currency")
    op.drop_column("transactions", "category_id")

    op.drop_index("ix_categories_user_id", table_name="categories", if_exists=True)
    op.drop_index("ix_categories_id", table_name="categories", if_exists=True)
    op.drop_table("categories")

    op.drop_index("ix_users_role", table_name="users", if_exists=True)
    op.drop_column("users", "updated_at")
    op.drop_column("users", "created_at")
    op.drop_column("users", "avatar_url")
    op.drop_column("users", "is_email_verified")
    op.drop_column("users", "is_active")
    op.drop_column("users", "role")




