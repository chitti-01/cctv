from datetime import datetime
from typing import List, Literal, Optional

from pydantic import BaseModel, Field

from app.schemas.image import ImageOut
from app.schemas.processing import ProcessingHistoryOut

InvestigationCategory = Literal[
    "theft",
    "unauthorized_access",
    "property_damage",
    "suspicious_activity",
    "lost_property",
    "other",
]
InvestigationPriority = Literal["low", "medium", "high", "critical"]
InvestigationStatus = Literal["open", "under_review", "pending", "resolved", "closed"]


class InvestigationCreateRequest(BaseModel):
    title: str = Field(min_length=3, max_length=255)
    description: str = Field(min_length=3, max_length=5000)
    incident_date: datetime
    incident_location: str = Field(min_length=2, max_length=255)
    category: InvestigationCategory
    priority: InvestigationPriority = "medium"
    status: InvestigationStatus = "open"
    assigned_officer_id: Optional[str] = None
    initial_note: Optional[str] = Field(default=None, max_length=3000)


class InvestigationUpdateRequest(BaseModel):
    title: Optional[str] = Field(default=None, min_length=3, max_length=255)
    description: Optional[str] = Field(default=None, min_length=3, max_length=5000)
    incident_date: Optional[datetime] = None
    incident_location: Optional[str] = Field(default=None, min_length=2, max_length=255)
    category: Optional[InvestigationCategory] = None
    priority: Optional[InvestigationPriority] = None
    status: Optional[InvestigationStatus] = None
    assigned_officer_id: Optional[str] = None


class AttachImageRequest(BaseModel):
    image_id: str
    notes: Optional[str] = Field(default=None, max_length=1000)


class AddInvestigationNoteRequest(BaseModel):
    content: str = Field(min_length=1, max_length=3000)


class AssignableOfficerOut(BaseModel):
    id: str
    full_name: str
    email: str
    badge_number: Optional[str] = None
    role: str


class InvestigationNoteOut(BaseModel):
    id: str
    investigation_id: str
    author_id: str
    author_name: str
    content: str
    created_at: datetime


class InvestigationAttachmentOut(BaseModel):
    id: str
    investigation_id: str
    image_id: str
    attached_by_id: str
    attached_by_name: str
    notes: Optional[str] = None
    attached_at: datetime
    image: ImageOut
    processing_history: List[ProcessingHistoryOut] = []


class InvestigationOut(BaseModel):
    id: str
    case_number: str
    title: str
    description: str
    incident_date: datetime
    incident_location: str
    category: str
    priority: str
    status: str
    assigned_officer_id: Optional[str] = None
    assigned_officer_name: Optional[str] = None
    created_by_id: str
    created_by_name: str
    image_count: int
    created_at: datetime
    updated_at: datetime


class InvestigationDetailOut(InvestigationOut):
    notes: List[InvestigationNoteOut] = []
    attachments: List[InvestigationAttachmentOut] = []


class InvestigationListResponse(BaseModel):
    items: List[InvestigationOut]
    total: int
