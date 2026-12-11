from datetime import datetime
from typing import List, Optional

from pydantic import BaseModel


class DashboardInvestigationSummary(BaseModel):
    id: str
    case_number: str
    title: str
    category: str
    priority: str
    status: str
    incident_date: datetime
    incident_location: str
    image_count: int
    assigned_officer_name: Optional[str] = None


class DashboardActivitySummary(BaseModel):
    id: str
    image_id: str
    image_filename: str
    processing_method: str
    provider_id: str
    status: str
    progress_percent: int
    duration_ms: Optional[int] = None
    created_at: datetime
    initiated_by_name: Optional[str] = None


class DashboardSummaryResponse(BaseModel):
    total_investigations: int
    total_images: int
    total_processed_images: int
    pending_jobs: int
    failed_jobs: int
    storage_usage_bytes: int
    storage_originals_bytes: int
    storage_processed_bytes: int
    recent_investigations: List[DashboardInvestigationSummary]
    recent_processing_activity: List[DashboardActivitySummary]
