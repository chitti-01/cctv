"""Add benchmark and multi-provider telemetry columns to processing tables

Revision ID: 0002_processing_benchmarks
Revises: 0001_initial_schema
Create Date: 2026-12-11
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0002_processing_benchmarks"
down_revision: Union[str, None] = "0001_initial_schema"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table("processing_jobs") as batch_op:
        batch_op.add_column(sa.Column("provider_name", sa.String(length=64), nullable=True))
        batch_op.add_column(sa.Column("input_width", sa.Integer(), nullable=True))
        batch_op.add_column(sa.Column("input_height", sa.Integer(), nullable=True))
        batch_op.add_column(sa.Column("input_file_size_bytes", sa.Integer(), nullable=True))
        batch_op.add_column(sa.Column("processing_duration_ms", sa.Integer(), nullable=True))
        batch_op.add_column(sa.Column("provider_duration_ms", sa.Integer(), nullable=True))
        batch_op.add_column(sa.Column("upload_duration_ms", sa.Integer(), nullable=True))
        batch_op.add_column(sa.Column("download_duration_ms", sa.Integer(), nullable=True))
        batch_op.add_column(sa.Column("http_status", sa.Integer(), nullable=True))
        batch_op.add_column(sa.Column("request_status", sa.String(length=32), nullable=True))
        batch_op.add_column(sa.Column("cost_estimate", sa.Float(), nullable=True))
        batch_op.add_column(sa.Column("error_category", sa.String(length=64), nullable=True))
        batch_op.add_column(sa.Column("error_details", sa.Text(), nullable=True))
        batch_op.alter_column("progress_percent", existing_type=sa.Integer(), nullable=True)
        batch_op.alter_column("progress_stage", existing_type=sa.String(length=120), type_=sa.String(length=160))

    op.create_index("ix_processing_jobs_provider_name", "processing_jobs", ["provider_name"], unique=False)

    with op.batch_alter_table("processing_history") as batch_op:
        batch_op.add_column(sa.Column("provider_name", sa.String(length=64), nullable=True))
        batch_op.add_column(sa.Column("input_width", sa.Integer(), nullable=True))
        batch_op.add_column(sa.Column("input_height", sa.Integer(), nullable=True))
        batch_op.add_column(sa.Column("input_file_size_bytes", sa.Integer(), nullable=True))
        batch_op.add_column(sa.Column("request_status", sa.String(length=32), nullable=True))
        batch_op.add_column(sa.Column("http_status", sa.Integer(), nullable=True))
        batch_op.add_column(sa.Column("processing_duration_ms", sa.Integer(), nullable=True))
        batch_op.add_column(sa.Column("provider_duration_ms", sa.Integer(), nullable=True))
        batch_op.add_column(sa.Column("upload_duration_ms", sa.Integer(), nullable=True))
        batch_op.add_column(sa.Column("download_duration_ms", sa.Integer(), nullable=True))
        batch_op.add_column(sa.Column("cost_estimate", sa.Float(), nullable=True))
        batch_op.add_column(sa.Column("output_file_size_bytes", sa.Integer(), nullable=True))
        batch_op.add_column(sa.Column("error_category", sa.String(length=64), nullable=True))
        batch_op.add_column(sa.Column("error_details", sa.Text(), nullable=True))

    op.create_index("ix_processing_history_provider_name", "processing_history", ["provider_name"], unique=False)


def downgrade() -> None:
    op.drop_index("ix_processing_history_provider_name", table_name="processing_history")
    with op.batch_alter_table("processing_history") as batch_op:
        batch_op.drop_column("error_details")
        batch_op.drop_column("error_category")
        batch_op.drop_column("output_file_size_bytes")
        batch_op.drop_column("cost_estimate")
        batch_op.drop_column("download_duration_ms")
        batch_op.drop_column("upload_duration_ms")
        batch_op.drop_column("provider_duration_ms")
        batch_op.drop_column("processing_duration_ms")
        batch_op.drop_column("http_status")
        batch_op.drop_column("request_status")
        batch_op.drop_column("input_file_size_bytes")
        batch_op.drop_column("input_height")
        batch_op.drop_column("input_width")
        batch_op.drop_column("provider_name")

    op.drop_index("ix_processing_jobs_provider_name", table_name="processing_jobs")
    with op.batch_alter_table("processing_jobs") as batch_op:
        batch_op.alter_column("progress_stage", existing_type=sa.String(length=160), type_=sa.String(length=120))
        batch_op.alter_column("progress_percent", existing_type=sa.Integer(), nullable=False)
        batch_op.drop_column("error_details")
        batch_op.drop_column("error_category")
        batch_op.drop_column("cost_estimate")
        batch_op.drop_column("request_status")
        batch_op.drop_column("http_status")
        batch_op.drop_column("download_duration_ms")
        batch_op.drop_column("upload_duration_ms")
        batch_op.drop_column("provider_duration_ms")
        batch_op.drop_column("processing_duration_ms")
        batch_op.drop_column("input_file_size_bytes")
        batch_op.drop_column("input_height")
        batch_op.drop_column("input_width")
        batch_op.drop_column("provider_name")
