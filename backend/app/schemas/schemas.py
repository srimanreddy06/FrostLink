"""Pydantic v2 schemas for request validation and typed API responses."""

from datetime import datetime
from typing import Any, Dict, List, Literal, Optional
from pydantic import BaseModel, EmailStr, Field

UserRole = Literal["donor", "ngo", "beneficiary", "volunteer", "admin"]
DonationCategory = Literal[
    "Blankets",
    "Jackets",
    "Sweaters",
    "Shoes",
    "Socks",
    "Winter kits",
    "Packaged food",
    "Other essentials",
]
DonationStatus = Literal[
    "Submitted",
    "Verified",
    "Collection Scheduled",
    "Collected",
    "In Inventory",
    "Allocated",
    "Dispatched",
    "Delivered",
    "Rejected",
]


# --- Auth ---
class RegisterRequest(BaseModel):
    email: EmailStr
    full_name: str = Field(min_length=2, max_length=120)
    password: str = Field(min_length=6, max_length=128)
    role: UserRole = "donor"
    org_id: Optional[str] = None
    area_code: Optional[str] = "AREA-A"
    phone: Optional[str] = None


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1)


class RefreshTokenRequest(BaseModel):
    refresh_token: str = Field(min_length=10)


class PasswordResetRequest(BaseModel):
    email: EmailStr


class PasswordResetConfirm(BaseModel):
    reset_token: str = Field(min_length=10)
    new_password: str = Field(min_length=6, max_length=128)


class UserProfile(BaseModel):
    user_id: str
    email: str
    full_name: str
    role: UserRole
    org_id: Optional[str] = None
    org_name: Optional[str] = None
    area_code: Optional[str] = None
    phone: Optional[str] = None
    profile_image_url: Optional[str] = None
    verification_doc_url: Optional[str] = None
    is_active: bool
    is_verified: bool
    is_demo: bool
    created_at: datetime

    model_config = {"from_attributes": True}


class AuthResponse(BaseModel):
    access_token: str
    refresh_token: Optional[str] = None
    token_type: str = "bearer"
    user: UserProfile


# --- Organisations ---
class OrganisationOut(BaseModel):
    org_id: str
    name: str
    org_type: str
    area_code: str
    area_name: str
    address: str
    latitude: float
    longitude: float
    capacity: int
    safety_stock_units: int
    verified: bool
    verification_doc_url: Optional[str] = None
    transport_available: bool
    contact_email: Optional[str] = None
    is_demo: bool

    model_config = {"from_attributes": True}


class OrganisationUpdate(BaseModel):
    name: Optional[str] = None
    address: Optional[str] = None
    capacity: Optional[int] = Field(default=None, ge=1)
    safety_stock_units: Optional[int] = Field(default=None, ge=0)
    transport_available: Optional[bool] = None
    verified: Optional[bool] = None


# --- Donations ---
class DonationCreate(BaseModel):
    title: str = Field(min_length=3, max_length=180)
    category: DonationCategory
    ai_suggested_category: Optional[str] = None
    ai_confidence: Optional[float] = None
    quantity: int = Field(ge=1, le=50000)
    condition: Literal["New", "Gently Used", "Packaged", "Refurbished"] = "New"
    description: Optional[str] = Field(default="", max_length=1000)
    image_url: Optional[str] = None
    pickup_location: str = Field(min_length=3, max_length=255)
    area_code: str = Field(default="AREA-A")
    target_org_id: Optional[str] = None
    availability_date: str
    expiry_date: Optional[str] = None
    scheduled_collection_at: Optional[str] = None


class DonationStatusUpdate(BaseModel):
    status: DonationStatus
    target_org_id: Optional[str] = None
    scheduled_collection_at: Optional[str] = None
    rejection_reason: Optional[str] = None


class ImageClassifyRequest(BaseModel):
    filename: str
    image_base64: Optional[str] = None
    hint: Optional[str] = None


class ImageClassifyResponse(BaseModel):
    suggested_category: str
    confidence: float
    labels: List[Dict[str, Any]]
    adapter_mode: str
    model_used: str
    note: str


class DonationOut(BaseModel):
    donation_id: str
    donor_id: str
    target_org_id: Optional[str] = None
    title: str
    category: str
    ai_suggested_category: Optional[str] = None
    ai_confidence: Optional[float] = None
    quantity: int
    condition: str
    description: Optional[str] = None
    image_url: Optional[str] = None
    pickup_location: str
    area_code: str
    availability_date: str
    expiry_date: Optional[str] = None
    scheduled_collection_at: Optional[str] = None
    status: str
    rejection_reason: Optional[str] = None
    is_demo: bool
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


# --- Relief Requests & WarmthOS ---
class ReliefRequestCreate(BaseModel):
    area_code: str = Field(default="AREA-A")
    area_name: Optional[str] = None
    latitude: Optional[float] = None
    longitude: Optional[float] = None
    people_affected: int = Field(ge=1, le=100000)
    category: DonationCategory
    required_quantity: int = Field(ge=1, le=100000)
    available_supplies: int = Field(default=0, ge=0, le=100000)
    shelter_availability: Literal["None", "Limited", "Adequate"] = "Limited"
    vulnerability_level: Literal["Critical", "High", "Moderate", "Low"] = "High"
    vulnerability_details: Optional[str] = Field(default=None, max_length=500)
    living_conditions: Optional[str] = Field(default=None, max_length=500)
    description: str = Field(min_length=5, max_length=1500)


class ReliefRequestVerify(BaseModel):
    action: Literal["verify", "reject", "flag"]
    reason: Optional[str] = None


class UrgencyOverrideRequest(BaseModel):
    urgency_score: Optional[float] = Field(default=None, ge=0, le=100)
    override_reason: Optional[str] = None
    simulate_temp_c: Optional[float] = None


class ReliefRequestOut(BaseModel):
    request_id: str
    requester_id: str
    org_id: Optional[str] = None
    area_code: str
    area_name: str
    latitude: float
    longitude: float
    people_affected: int
    category: str
    required_quantity: int
    fulfilled_quantity: int
    available_supplies: int
    shelter_availability: str
    vulnerability_level: str
    vulnerability_details: Optional[str] = None
    living_conditions: Optional[str] = None
    description: str
    status: str
    urgency_score: float
    priority_level: str
    urgency_breakdown: Optional[Dict[str, Any]] = None
    urgency_reasons: Optional[List[str]] = None
    urgency_overridden: bool
    override_reason: Optional[str] = None
    ai_summary: Optional[str] = None
    weather_temp_c: Optional[float] = None
    weather_condition: Optional[str] = None
    is_demo: bool
    submitted_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


# --- Inventory ---
class InventoryCreate(BaseModel):
    org_id: Optional[str] = None
    item_name: str = Field(min_length=2, max_length=160)
    category: DonationCategory
    quantity_total: int = Field(ge=1, le=100000)
    safety_stock: int = Field(default=50, ge=0, le=50000)
    condition: str = "New"
    expiry_date: Optional[str] = None


class InventoryUpdate(BaseModel):
    quantity_available: Optional[int] = Field(default=None, ge=0)
    safety_stock: Optional[int] = Field(default=None, ge=0)
    status: Optional[Literal["available", "quarantined", "expired"]] = None
    expiry_date: Optional[str] = None


class InventoryOut(BaseModel):
    inventory_id: str
    org_id: str
    org_name: Optional[str] = None
    area_code: Optional[str] = None
    source_donation_id: Optional[str] = None
    item_name: str
    category: str
    quantity_total: int
    quantity_available: int
    quantity_reserved: int
    safety_stock: int
    condition: str
    expiry_date: Optional[str] = None
    status: str
    version: int
    is_demo: bool
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


# --- Matching ---
class MatchingRecommendRequest(BaseModel):
    request_id: Optional[str] = None
    allow_inter_ngo: bool = True


class AllocationOut(BaseModel):
    allocation_id: str
    request_id: str
    inventory_id: str
    source_org_id: str
    source_org_name: Optional[str] = None
    target_org_id: Optional[str] = None
    target_area: Optional[str] = None
    category: str
    recommended_quantity: int
    approved_quantity: int
    matching_score: float
    estimated_distance_km: float
    explanation: str
    unmet_demand_after: int
    status: str
    approved_by: Optional[str] = None
    is_demo: bool
    created_at: datetime

    model_config = {"from_attributes": True}


class AllocationDecisionRequest(BaseModel):
    approved_quantity: Optional[int] = Field(default=None, ge=1)
    reason: Optional[str] = None


# --- Transfers ---
class TransferCreate(BaseModel):
    source_org_id: str
    target_org_id: str
    inventory_id: str
    quantity: int = Field(ge=1, le=50000)
    reason: str = Field(min_length=3, max_length=500)


class TransferOut(BaseModel):
    transfer_id: str
    source_org_id: str
    source_org_name: Optional[str] = None
    target_org_id: str
    target_org_name: Optional[str] = None
    inventory_id: str
    category: str
    quantity: int
    matching_score: float
    estimated_distance_km: float
    reason: str
    status: str
    requested_by: Optional[str] = None
    approved_by: Optional[str] = None
    is_demo: bool
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


# --- Deliveries & QR ---
class DeliveryCreate(BaseModel):
    allocation_id: Optional[str] = None
    transfer_id: Optional[str] = None
    donation_id: Optional[str] = None
    source_org_id: Optional[str] = None
    target_org_id: Optional[str] = None
    volunteer_id: Optional[str] = None
    category: str
    quantity: int = Field(ge=1)
    pickup_location: str
    dropoff_location: str
    notes: Optional[str] = None


class DeliveryStatusUpdate(BaseModel):
    status: Literal["Pending Assignment", "Assigned", "Picked Up", "Dispatched", "In Transit", "Delivered"]
    volunteer_id: Optional[str] = None
    evidence_url: Optional[str] = None
    notes: Optional[str] = None


class QRGenerateRequest(BaseModel):
    step_type: Literal["pickup", "dispatch", "delivery"] = "delivery"


class QRGenerateResponse(BaseModel):
    token_id: str
    delivery_id: str
    step_type: str
    qr_payload: str
    qr_image_base64: str
    expires_at: datetime


class QRVerifyRequest(BaseModel):
    qr_payload: str
    evidence_url: Optional[str] = None
    notes: Optional[str] = None


class QRVerifyResponse(BaseModel):
    verified: bool
    delivery_id: str
    step_type: str
    new_delivery_status: str
    verified_at: datetime
    message: str


class DeliveryOut(BaseModel):
    delivery_id: str
    allocation_id: Optional[str] = None
    transfer_id: Optional[str] = None
    donation_id: Optional[str] = None
    source_org_id: Optional[str] = None
    target_org_id: Optional[str] = None
    volunteer_id: Optional[str] = None
    category: str
    quantity: int
    pickup_location: str
    dropoff_location: str
    status: str
    evidence_url: Optional[str] = None
    beneficiary_confirmed: bool
    notes: Optional[str] = None
    timeline: List[Dict[str, Any]]
    is_demo: bool
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


# --- Intelligence & Admin ---
class AssistantQueryRequest(BaseModel):
    question: str = Field(min_length=2, max_length=600)


class AssistantQueryResponse(BaseModel):
    answer: str
    data_points: Dict[str, Any]
    adapter_mode: str
    model_used: str
    disclaimer: str


class EmergencyModeRequest(BaseModel):
    enabled: bool
    reason: Optional[str] = None


class ComplaintCreate(BaseModel):
    subject: str = Field(min_length=3, max_length=180)
    description: str = Field(min_length=5, max_length=1000)
    related_entity_id: Optional[str] = None


class ComplaintUpdate(BaseModel):
    status: Literal["Open", "Reviewing", "Resolved"]
    resolution_note: Optional[str] = None
