from datetime import datetime
from typing import Any, Dict, Optional

from sqlalchemy import DateTime, Float, ForeignKey, Integer, JSON, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, generate_uuid, utc_now


class ProcessingJob(Base):
    __tablename__ = "processing_jobs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=generate_uuid)
    image_id: Mapped[str] = mapped_column(String(36), ForeignKey("images.id", ondelete="CASCADE"), nullable=False, index=True)
    initiated_by_id: Mapped[str] = mapped_column(String(36), ForeignKey("users.id"), nullable=False, index=True)

    provider_id: Mapped[str] = mapped_column(String(64), nullable=False)
    provider_name: Mapped[Optional[str]] = mapped_column(String(64), nullable=True, index=True)
    processing_method: Mapped[str] = mapped_column(String(32), nullable=False, default="conventional")
    model_name: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    model_version: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    parameters_json: Mapped[Dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)

    input_width: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    input_height: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    input_file_size_bytes: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)

    status: Mapped[str] = mapped_column(String(32), nullable=False, default="queued", index=True)
    progress_percent: Mapped[Optional[int]] = mapped_column(Integer, nullable=True, default=None)
    progress_stage: Mapped[Optional[str]] = mapped_column(String(160), nullable=True)
    estimated_seconds: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)

    started_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    duration_ms: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)

    processing_duration_ms: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    provider_duration_ms: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    upload_duration_ms: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    download_duration_ms: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    http_status: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    request_status: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)
    cost_estimate: Mapped[Optional[float]] = mapped_column(Float, nullable=True)

    error_message: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    error_category: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    error_details: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    output_storage_key: Mapped[Optional[str]] = mapped_column(String(512), nullable=True)
    output_width: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    output_height: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    output_file_size_bytes: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    output_sha256_hash: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False, index=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False)

    image = relationship("ImageAsset", back_populates="processing_jobs")
    initiated_by = relationship("User", foreign_keys=[initiated_by_id], lazy="joined")


class ProcessingHistory(Base):
    __tablename__ = "processing_history"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=generate_uuid)
    image_id: Mapped[str] = mapped_column(String(36), ForeignKey("images.id", ondelete="CASCADE"), nullable=False, index=True)
    job_id: Mapped[str] = mapped_column(String(36), ForeignKey("processing_jobs.id", ondelete="CASCADE"), nullable=False, index=True)
    initiated_by_id: Mapped[str] = mapped_column(String(36), ForeignKey("users.id"), nullable=False, index=True)

    processing_method: Mapped[str] = mapped_column(String(32), nullable=False)
    provider_id: Mapped[str] = mapped_column(String(64), nullable=False)
    provider_name: Mapped[Optional[str]] = mapped_column(String(64), nullable=True, index=True)
    model_name: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    model_version: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    parameters_json: Mapped[Dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)

    input_width: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    input_height: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    input_file_size_bytes: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)

    status: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    request_status: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)
    http_status: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)

    duration_ms: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    processing_duration_ms: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    provider_duration_ms: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    upload_duration_ms: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    download_duration_ms: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    cost_estimate: Mapped[Optional[float]] = mapped_column(Float, nullable=True)

    output_storage_key: Mapped[Optional[str]] = mapped_column(String(512), nullable=True)
    output_width: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    output_height: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    output_file_size_bytes: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    output_sha256_hash: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)

    error_message: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    error_category: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    error_details: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False, index=True)

    image = relationship("ImageAsset", back_populates="processing_history")
    initiated_by = relationship("User", foreign_keys=[initiated_by_id], lazy="joined")
    job = relationship("ProcessingJob", foreign_keys=[job_id], lazy="joined")
