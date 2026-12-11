from sqlalchemy import distinct, func
from sqlalchemy.orm import Session

from app.core.permissions import (
    PERM_IMAGES_READ_ALL,
    PERM_INVESTIGATIONS_READ_ALL,
    user_has_permission,
)
from app.models.image import ImageAsset
from app.models.investigation import Investigation, InvestigationAttachment
from app.models.processing import ProcessingJob
from app.models.user import User
from app.schemas.dashboard import (
    DashboardActivitySummary,
    DashboardInvestigationSummary,
    DashboardSummaryResponse,
)


def get_dashboard_summary(db: Session, current_user: User) -> DashboardSummaryResponse:
    can_read_all_cases = user_has_permission(current_user, PERM_INVESTIGATIONS_READ_ALL)
    can_read_all_images = user_has_permission(current_user, PERM_IMAGES_READ_ALL)

    inv_query = db.query(Investigation)
    if not can_read_all_cases:
        inv_query = inv_query.filter(
            (Investigation.created_by_id == current_user.id)
            | (Investigation.assigned_officer_id == current_user.id)
        )

    total_investigations = inv_query.count()
    recent_invs = inv_query.order_by(Investigation.updated_at.desc()).limit(5).all()

    recent_inv_items = []
    for inv in recent_invs:
        img_count = (
            db.query(func.count(InvestigationAttachment.id))
            .filter(InvestigationAttachment.investigation_id == inv.id)
            .scalar()
            or 0
        )
        recent_inv_items.append(
            DashboardInvestigationSummary(
                id=inv.id,
                case_number=inv.case_number,
                title=inv.title,
                category=inv.category,
                priority=inv.priority,
                status=inv.status,
                incident_date=inv.incident_date,
                incident_location=inv.incident_location,
                image_count=int(img_count),
                assigned_officer_name=inv.assigned_officer.full_name if inv.assigned_officer else None,
            )
        )

    img_query = db.query(ImageAsset)
    if not can_read_all_images:
        attached_img_ids = (
            db.query(InvestigationAttachment.image_id)
            .join(Investigation, Investigation.id == InvestigationAttachment.investigation_id)
            .filter(
                (Investigation.created_by_id == current_user.id)
                | (Investigation.assigned_officer_id == current_user.id)
            )
        )
        img_query = img_query.filter(
            (ImageAsset.uploaded_by_id == current_user.id)
            | (ImageAsset.id.in_(attached_img_ids))
        )

    accessible_image_ids_subq = img_query.with_entities(ImageAsset.id)
    total_images = img_query.count()

    storage_originals_bytes = (
        img_query.with_entities(func.coalesce(func.sum(ImageAsset.file_size_bytes), 0)).scalar() or 0
    )

    job_base_query = db.query(ProcessingJob).filter(ProcessingJob.image_id.in_(accessible_image_ids_subq))

    total_processed_images = (
        job_base_query.filter(ProcessingJob.status == "completed")
        .with_entities(func.count(distinct(ProcessingJob.image_id)))
        .scalar()
        or 0
    )
    pending_jobs = (
        job_base_query.filter(ProcessingJob.status.in_(["queued", "processing"])).count()
    )
    failed_jobs = job_base_query.filter(ProcessingJob.status == "failed").count()

    storage_processed_bytes = (
        job_base_query.filter(ProcessingJob.status == "completed")
        .with_entities(func.coalesce(func.sum(ProcessingJob.output_file_size_bytes), 0))
        .scalar()
        or 0
    )

    recent_jobs = job_base_query.order_by(ProcessingJob.created_at.desc()).limit(8).all()
    recent_activity = [
        DashboardActivitySummary(
            id=job.id,
            image_id=job.image_id,
            image_filename=job.image.original_filename if job.image else "Evidence Image",
            processing_method=job.processing_method,
            provider_id=job.provider_id,
            status=job.status,
            progress_percent=job.progress_percent,
            duration_ms=job.duration_ms,
            created_at=job.created_at,
            initiated_by_name=job.initiated_by.full_name if job.initiated_by else None,
        )
        for job in recent_jobs
    ]

    return DashboardSummaryResponse(
        total_investigations=total_investigations,
        total_images=total_images,
        total_processed_images=int(total_processed_images),
        pending_jobs=pending_jobs,
        failed_jobs=failed_jobs,
        storage_usage_bytes=int(storage_originals_bytes) + int(storage_processed_bytes),
        storage_originals_bytes=int(storage_originals_bytes),
        storage_processed_bytes=int(storage_processed_bytes),
        recent_investigations=recent_inv_items,
        recent_processing_activity=recent_activity,
    )
