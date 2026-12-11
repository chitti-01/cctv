from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Event, Lock
import time
from typing import Dict, Optional

from sqlalchemy.orm import Session, sessionmaker

from app.core.config import get_settings
from app.db.base import utc_now
from app.db.session import SessionLocal
from app.models.image import ImageAsset
from app.models.processing import ProcessingHistory, ProcessingJob
from app.models.user import User
from app.services.audit import record_audit_event
from app.services.processing.base import JobCancelledException, ProviderError, sanitize_secret
from app.services.processing.registry import provider_registry
from app.services.processing.schemas.provider import ProcessingParameters
from app.services.storage import LocalFilesystemStorage


class ProcessingRunner:
    def __init__(self) -> None:
        self._executor = ThreadPoolExecutor(max_workers=2, thread_name_prefix="cctv-proc")
        self._cancel_events: Dict[str, Event] = {}
        self._lock = Lock()
        self._sync_override: bool | None = None
        self._session_factory: sessionmaker[Session] = SessionLocal

    def set_test_mode(self, sync_mode: bool, session_factory: sessionmaker[Session]) -> None:
        self._sync_override = sync_mode
        self._session_factory = session_factory

    def _is_sync(self) -> bool:
        if self._sync_override is not None:
            return self._sync_override
        return get_settings().PROCESSING_SYNC_MODE

    def submit(self, job_id: str, storage_root: str | None = None) -> None:
        cancel_event = Event()
        with self._lock:
            self._cancel_events[job_id] = cancel_event

        if self._is_sync():
            self._execute_job(job_id, cancel_event, storage_root)
        else:
            self._executor.submit(self._execute_job, job_id, cancel_event, storage_root)

    def request_cancel(self, job_id: str) -> bool:
        with self._lock:
            ev = self._cancel_events.get(job_id)
            if ev:
                ev.set()
                return True
        return False

    def _execute_job(self, job_id: str, cancel_event: Event, storage_root: str | None) -> None:
        db = self._session_factory()
        try:
            job = db.query(ProcessingJob).filter(ProcessingJob.id == job_id).first()
            if not job:
                return
            if job.status == "cancelled" or cancel_event.is_set():
                self._mark_cancelled(db, job)
                return

            image = db.query(ImageAsset).filter(ImageAsset.id == job.image_id).first()
            actor = db.query(User).filter(User.id == job.initiated_by_id).first()
            if not image:
                self._mark_failed(
                    db, job, image, actor,
                    reason="Source image record missing.",
                    error_category="missing_source",
                )
                return

            storage = LocalFilesystemStorage(Path(storage_root) if storage_root else None)
            if not storage.exists(image.storage_key):
                self._mark_failed(
                    db, job, image, actor,
                    reason="Source image file is missing from storage.",
                    error_category="missing_source",
                )
                return

            # Strictly execute ONLY the single provider assigned to this job; NEVER fall back
            provider = provider_registry.get_provider(job.provider_id)
            configured, unavail_reason = provider.validate_configuration()
            if not configured:
                self._mark_failed(
                    db, job, image, actor,
                    reason=unavail_reason or "Selected provider is not configured.",
                    error_category="provider_unavailable",
                )
                return

            params = ProcessingParameters.model_validate(job.parameters_json or {})

            job.status = "processing"
            job.request_status = "processing"
            job.started_at = utc_now()
            job.progress_percent = 5 if provider.is_local_cv else None
            job.progress_stage = f"Starting {provider.display_name}"
            job.input_width = image.width
            job.input_height = image.height
            job.input_file_size_bytes = image.file_size_bytes
            image.status = "processing"

            record_audit_event(
                db,
                action="PROCESSING_STARTED",
                entity_type="processing_job",
                entity_id=job.id,
                actor=actor,
                details={
                    "image_id": image.id,
                    "provider_id": provider.provider_id,
                    "provider_name": provider.provider_name,
                    "model_name": provider.model_name,
                },
            )
            db.commit()

            t0 = time.perf_counter()

            def _on_progress(percent: Optional[int], stage: str) -> None:
                job.progress_percent = percent if provider.is_local_cv else None
                job.progress_stage = stage[:160]
                db.commit()

            raw_bytes = storage.read_bytes(image.storage_key)
            result = provider.process_image(
                raw_bytes,
                image.mime_type,
                image.original_filename,
                params,
                progress_cb=_on_progress,
                cancel_event=cancel_event,
            )

            total_ms = max(1, int(round((time.perf_counter() - t0) * 1000)))
            out_key, out_sha256 = storage.save_processed(job.id, result.output_bytes, ext="png")

            job.status = "completed"
            job.request_status = "succeeded"
            job.progress_percent = 100
            job.progress_stage = "Completed"
            job.completed_at = utc_now()
            job.duration_ms = total_ms
            job.processing_duration_ms = result.metrics.processing_duration_ms or total_ms
            job.provider_duration_ms = result.metrics.provider_duration_ms
            job.upload_duration_ms = result.metrics.upload_duration_ms
            job.download_duration_ms = result.metrics.download_duration_ms
            job.http_status = result.metrics.http_status
            job.cost_estimate = result.metrics.cost_estimate

            job.provider_name = result.provider_name
            job.model_name = result.model_name
            job.model_version = result.model_version
            job.processing_method = result.processing_method
            params_payload = result.effective_parameters.model_dump()
            if result.input_metadata:
                params_payload["input_preprocessing"] = result.input_metadata
            job.parameters_json = params_payload

            job.output_storage_key = out_key
            job.output_width = result.output_width
            job.output_height = result.output_height
            job.output_file_size_bytes = len(result.output_bytes)
            job.output_sha256_hash = out_sha256
            image.status = "completed"

            self._append_history(db, job)
            audit_details = {
                "image_id": image.id,
                "provider_name": job.provider_name,
                "model_name": job.model_name,
                "processing_method": job.processing_method,
                "duration_ms": total_ms,
                "provider_duration_ms": job.provider_duration_ms,
                "http_status": job.http_status,
                "output_width": result.output_width,
                "output_height": result.output_height,
                "original_sha256": image.sha256_hash,
            }
            if result.input_metadata:
                audit_details.update(
                    {
                        "original_width": result.input_metadata.get("original_width"),
                        "original_height": result.input_metadata.get("original_height"),
                        "provider_input_width": result.input_metadata.get("provider_input_width"),
                        "provider_input_height": result.input_metadata.get("provider_input_height"),
                        "provider_input_downscaled": result.input_metadata.get("downscaled"),
                    }
                )
            record_audit_event(
                db,
                action="PROCESSING_COMPLETED",
                entity_type="processing_job",
                entity_id=job.id,
                actor=actor,
                details=audit_details,
            )
            db.commit()

        except JobCancelledException:
            db.rollback()
            job = db.query(ProcessingJob).filter(ProcessingJob.id == job_id).first()
            if job:
                self._mark_cancelled(db, job)
        except ProviderError as p_err:
            db.rollback()
            job = db.query(ProcessingJob).filter(ProcessingJob.id == job_id).first()
            if job:
                image = db.query(ImageAsset).filter(ImageAsset.id == job.image_id).first()
                actor = db.query(User).filter(User.id == job.initiated_by_id).first()
                self._mark_failed(
                    db,
                    job,
                    image,
                    actor,
                    reason=p_err.message,
                    error_category=p_err.error_category,
                    http_status=p_err.http_status,
                    error_details=p_err.details,
                )
        except Exception as exc:
            db.rollback()
            settings = get_settings()
            safe_msg = str(exc)
            for secret in (settings.NVIDIA_API_KEY, settings.STABILITY_API_KEY, settings.REPLICATE_API_TOKEN):
                safe_msg = sanitize_secret(safe_msg, secret)
            job = db.query(ProcessingJob).filter(ProcessingJob.id == job_id).first()
            if job:
                image = db.query(ImageAsset).filter(ImageAsset.id == job.image_id).first()
                actor = db.query(User).filter(User.id == job.initiated_by_id).first()
                self._mark_failed(
                    db,
                    job,
                    image,
                    actor,
                    reason=safe_msg,
                    error_category="unexpected_error",
                    error_details=safe_msg,
                )
        finally:
            with self._lock:
                self._cancel_events.pop(job_id, None)
            db.close()

    def _append_history(self, db: Session, job: ProcessingJob) -> None:
        existing = db.query(ProcessingHistory).filter(ProcessingHistory.job_id == job.id).first()
        if existing:
            return
        db.add(
            ProcessingHistory(
                image_id=job.image_id,
                job_id=job.id,
                initiated_by_id=job.initiated_by_id,
                processing_method=job.processing_method,
                provider_id=job.provider_id,
                provider_name=job.provider_name,
                model_name=job.model_name,
                model_version=job.model_version,
                parameters_json=job.parameters_json,
                input_width=job.input_width,
                input_height=job.input_height,
                input_file_size_bytes=job.input_file_size_bytes,
                status=job.status,
                request_status=job.request_status,
                http_status=job.http_status,
                duration_ms=job.duration_ms,
                processing_duration_ms=job.processing_duration_ms,
                provider_duration_ms=job.provider_duration_ms,
                upload_duration_ms=job.upload_duration_ms,
                download_duration_ms=job.download_duration_ms,
                cost_estimate=job.cost_estimate,
                output_storage_key=job.output_storage_key,
                output_width=job.output_width,
                output_height=job.output_height,
                output_file_size_bytes=job.output_file_size_bytes,
                output_sha256_hash=job.output_sha256_hash,
                error_message=job.error_message,
                error_category=job.error_category,
                error_details=job.error_details,
            )
        )

    def _mark_cancelled(self, db: Session, job: ProcessingJob) -> None:
        image = db.query(ImageAsset).filter(ImageAsset.id == job.image_id).first()
        actor = db.query(User).filter(User.id == job.initiated_by_id).first()
        job.status = "cancelled"
        job.request_status = "cancelled"
        job.progress_stage = "Cancelled"
        job.completed_at = utc_now()
        if image:
            has_completed = (
                db.query(ProcessingJob.id)
                .filter(ProcessingJob.image_id == image.id, ProcessingJob.status == "completed")
                .first()
            )
            image.status = "completed" if has_completed else "cancelled"
        self._append_history(db, job)
        record_audit_event(
            db,
            action="PROCESSING_CANCELLED",
            entity_type="processing_job",
            entity_id=job.id,
            actor=actor,
            details={"image_id": job.image_id, "provider_id": job.provider_id},
        )
        db.commit()

    def _mark_failed(
        self,
        db: Session,
        job: ProcessingJob,
        image: ImageAsset | None,
        actor: User | None,
        reason: str,
        error_category: str = "provider_error",
        http_status: Optional[int] = None,
        error_details: Optional[str] = None,
    ) -> None:
        now = utc_now()
        elapsed_ms = None
        if job.started_at:
            start = job.started_at
            if start.tzinfo is None:
                start = start.replace(tzinfo=now.tzinfo)
            elapsed_ms = max(1, int(round((now - start).total_seconds() * 1000)))

        job.status = "failed"
        job.request_status = "failed"
        job.progress_stage = "Failed"
        job.error_message = reason[:1000]
        job.error_category = error_category
        job.error_details = (error_details or reason)[:2000]
        job.http_status = http_status
        job.completed_at = now
        job.duration_ms = elapsed_ms
        job.processing_duration_ms = elapsed_ms
        if image:
            has_completed = (
                db.query(ProcessingJob.id)
                .filter(ProcessingJob.image_id == image.id, ProcessingJob.status == "completed")
                .first()
            )
            image.status = "completed" if has_completed else "failed"
        self._append_history(db, job)
        record_audit_event(
            db,
            action="PROCESSING_FAILED",
            entity_type="processing_job",
            entity_id=job.id,
            actor=actor,
            details={
                "image_id": job.image_id,
                "provider_id": job.provider_id,
                "error_category": error_category,
                "http_status": http_status,
                "error": reason[:300],
            },
        )
        db.commit()


processing_runner = ProcessingRunner()
