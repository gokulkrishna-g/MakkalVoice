"""Pydantic v2 request and response schemas for MakkalVoice API."""
from __future__ import annotations

from datetime import date, datetime
from typing import Any, Optional
from pydantic import BaseModel, Field


# --- Auth ---
class OTPRequestIn(BaseModel):
    identifier: str = Field(..., min_length=6, max_length=160)
    purpose: str = Field(default="PUBLIC_LOGIN")  # PUBLIC_LOGIN or ADMIN_2FA


class PublicRegisterIn(BaseModel):
    full_name: str = Field(..., min_length=2, max_length=120)
    phone: str = Field(..., min_length=8, max_length=20)
    otp_code: str = Field(..., min_length=4, max_length=8)
    preferred_lang: str = Field(default="ta")
    ward_number: Optional[int] = None


class PublicOTPLoginIn(BaseModel):
    phone: str = Field(..., min_length=8, max_length=20)
    otp_code: str = Field(..., min_length=4, max_length=8)


class WorkerLoginIn(BaseModel):
    worker_code: str
    password: str


class AdminLoginStep1In(BaseModel):
    email: str
    password: str


class AdminLoginStep2In(BaseModel):
    email: str
    otp_code: str


class LanguageUpdateIn(BaseModel):
    preferred_lang: str = Field(..., pattern="^(ta|en)$")


class UserOut(BaseModel):
    id: int
    role: str
    full_name: str
    phone: Optional[str] = None
    email: Optional[str] = None
    worker_code: Optional[str] = None
    preferred_lang: str
    department_id: Optional[int] = None
    ward_id: Optional[int] = None
    plagiarism_strikes: int = 0
    focus_priority_score: float = 1.0
    last_plagiarism_at: Optional[datetime] = None
    plagiarism_note: Optional[str] = None
    is_synthetic: bool = False

    model_config = {"from_attributes": True}


# --- Complaints ---
class ComplaintCreateIn(BaseModel):
    category: str
    title: str = Field(..., min_length=4, max_length=200)
    description: str = Field(..., min_length=8)
    language: str = Field(default="ta")
    severity: str = Field(default="MEDIUM")
    latitude: float = Field(..., ge=10.80, le=11.20)
    longitude: float = Field(..., ge=76.75, le=77.15)
    address_text: str = Field(default="")
    privacy_location_blurred: bool = False
    consent_given: bool = True


class AssignmentCreateIn(BaseModel):
    department_id: int
    assigned_worker_id: Optional[int] = None
    role_type: str = Field(default="LEAD")  # LEAD or SUPPORTING
    subtask_title: str


class MultiDepartmentAssignIn(BaseModel):
    lead_department_id: int
    lead_subtask: str = "Primary site inspection and remediation"
    supporting_departments: list[AssignmentCreateIn] = []


class WorkerTransferIn(BaseModel):
    action_type: str = Field(..., pattern="^(TRANSFER|REJECTION)$")
    to_department_id: Optional[int] = None
    reason: str = Field(..., min_length=8, max_length=500)


class DisputeResolveIn(BaseModel):
    decision: str = Field(..., pattern="^(APPROVED|OVERRIDDEN)$")
    final_department_id: Optional[int] = None
    admin_decision_note: str = Field(..., min_length=5)


class CitizenConfirmIn(BaseModel):
    confirmed: bool
    rating: int = Field(default=5, ge=1, le=5)
    feedback: str = ""


class BudgetSimIn(BaseModel):
    total_budget_inr: float = Field(..., gt=0)
    prioritize_by: str = Field(default="impact_per_rupee")  # impact_per_rupee, severity, complaint_count
    zone_filter: Optional[str] = None


class WorkerCreateIn(BaseModel):
    full_name: str
    worker_code: str
    password: str = Field(..., min_length=6)
    department_id: int
    ward_id: Optional[int] = None
    phone: Optional[str] = None
    preferred_lang: str = "ta"


class WardCreateUpdateIn(BaseModel):
    ward_name: Optional[str] = None
    ward_name_ta: Optional[str] = None
    zone_name: Optional[str] = None


class DepartmentCreateUpdateIn(BaseModel):
    name: Optional[str] = None
    name_ta: Optional[str] = None
    sla_hours: Optional[int] = None
    parent_agency: Optional[str] = None
