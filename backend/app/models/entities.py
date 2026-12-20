"""SQLAlchemy ORM models for PostgreSQL (production) and SQLite (local development)."""

from datetime import datetime, timezone
from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Column,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    JSON,
    String,
    Text,
)
from sqlalchemy.orm import relationship

from app.config.database import Base


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


class Organisation(Base):
    __tablename__ = "organisations"

    org_id = Column(String(32), primary_key=True, index=True)
    name = Column(String(160), nullable=False)
    org_type = Column(String(32), nullable=False, index=True)  # ngo | shelter
    area_code = Column(String(32), nullable=False, index=True)
    area_name = Column(String(120), nullable=False)
    address = Column(String(255), nullable=False)
    latitude = Column(Float, nullable=False)
    longitude = Column(Float, nullable=False)
    capacity = Column(Integer, default=500, nullable=False)
    safety_stock_units = Column(Integer, default=100, nullable=False)
    verified = Column(Boolean, default=True, nullable=False)
    verification_doc_url = Column(String(512), nullable=True)
    transport_available = Column(Boolean, default=True, nullable=False)
    contact_email = Column(String(160), nullable=True)
    is_demo = Column(Boolean, default=True, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)


class User(Base):
    __tablename__ = "users"

    user_id = Column(String(32), primary_key=True, index=True)
    email = Column(String(160), unique=True, nullable=False, index=True)
    full_name = Column(String(160), nullable=False)
    password_hash = Column(String(255), nullable=False)
    role = Column(String(32), nullable=False, index=True)  # donor | ngo | beneficiary | volunteer | admin
    org_id = Column(String(32), ForeignKey("organisations.org_id"), nullable=True)
    area_code = Column(String(32), nullable=True)
    phone = Column(String(40), nullable=True)
    profile_image_url = Column(String(512), nullable=True)
    verification_doc_url = Column(String(512), nullable=True)
    is_active = Column(Boolean, default=True, nullable=False)
    is_verified = Column(Boolean, default=True, nullable=False)
    approved_by = Column(String(32), nullable=True)
    approved_at = Column(DateTime(timezone=True), nullable=True)
    is_demo = Column(Boolean, default=True, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)

    organisation = relationship("Organisation")


class RefreshToken(Base):
    __tablename__ = "refresh_tokens"

    token_id = Column(String(36), primary_key=True, index=True)
    user_id = Column(String(32), ForeignKey("users.user_id", ondelete="CASCADE"), nullable=False, index=True)
    token_hash = Column(String(128), unique=True, nullable=False, index=True)
    expires_at = Column(DateTime(timezone=True), nullable=False)
    is_revoked = Column(Boolean, default=False, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)

    user = relationship("User")


class PasswordResetToken(Base):
    __tablename__ = "password_reset_tokens"

    token_id = Column(String(36), primary_key=True, index=True)
    user_id = Column(String(32), ForeignKey("users.user_id", ondelete="CASCADE"), nullable=False, index=True)
    token_hash = Column(String(128), unique=True, nullable=False, index=True)
    expires_at = Column(DateTime(timezone=True), nullable=False)
    is_used = Column(Boolean, default=False, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)

    user = relationship("User")


class Donation(Base):
    __tablename__ = "donations"

    donation_id = Column(String(32), primary_key=True, index=True)
    donor_id = Column(String(32), ForeignKey("users.user_id"), nullable=False, index=True)
    target_org_id = Column(String(32), ForeignKey("organisations.org_id"), nullable=True, index=True)
    title = Column(String(180), nullable=False)
    category = Column(String(64), nullable=False, index=True)
    ai_suggested_category = Column(String(64), nullable=True)
    ai_confidence = Column(Float, nullable=True)
    quantity = Column(Integer, nullable=False)
    condition = Column(String(64), nullable=False)
    description = Column(Text, nullable=True)
    image_url = Column(String(512), nullable=True)
    pickup_location = Column(String(255), nullable=False)
    area_code = Column(String(32), nullable=False, index=True)
    availability_date = Column(String(32), nullable=False)
    expiry_date = Column(String(32), nullable=True)
    scheduled_collection_at = Column(String(64), nullable=True)
    status = Column(String(40), default="Submitted", nullable=False, index=True)
    rejection_reason = Column(Text, nullable=True)
    is_demo = Column(Boolean, default=True, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False)

    donor = relationship("User")
    target_org = relationship("Organisation")


class Inventory(Base):
    __tablename__ = "inventory"
    __table_args__ = (
        CheckConstraint("quantity_available >= 0", name="ck_inv_available_non_neg"),
        CheckConstraint("quantity_reserved >= 0", name="ck_inv_reserved_non_neg"),
    )

    inventory_id = Column(String(32), primary_key=True, index=True)
    org_id = Column(String(32), ForeignKey("organisations.org_id"), nullable=False, index=True)
    source_donation_id = Column(String(32), ForeignKey("donations.donation_id"), nullable=True)
    item_name = Column(String(160), nullable=False)
    category = Column(String(64), nullable=False, index=True)
    quantity_total = Column(Integer, nullable=False)
    quantity_available = Column(Integer, nullable=False)
    quantity_reserved = Column(Integer, default=0, nullable=False)
    safety_stock = Column(Integer, default=50, nullable=False)
    condition = Column(String(64), default="New", nullable=False)
    expiry_date = Column(String(32), nullable=True, index=True)
    status = Column(String(32), default="available", nullable=False, index=True)
    version = Column(Integer, default=1, nullable=False)
    is_demo = Column(Boolean, default=True, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False)

    organisation = relationship("Organisation")


class ReliefRequest(Base):
    __tablename__ = "relief_requests"

    request_id = Column(String(32), primary_key=True, index=True)
    requester_id = Column(String(32), ForeignKey("users.user_id"), nullable=False, index=True)
    org_id = Column(String(32), ForeignKey("organisations.org_id"), nullable=True, index=True)
    area_code = Column(String(32), nullable=False, index=True)
    area_name = Column(String(120), nullable=False)
    latitude = Column(Float, nullable=False)
    longitude = Column(Float, nullable=False)
    people_affected = Column(Integer, nullable=False)
    category = Column(String(64), nullable=False, index=True)
    required_quantity = Column(Integer, nullable=False)
    fulfilled_quantity = Column(Integer, default=0, nullable=False)
    available_supplies = Column(Integer, default=0, nullable=False)
    shelter_availability = Column(String(64), nullable=False)
    vulnerability_level = Column(String(32), nullable=False)
    vulnerability_details = Column(Text, nullable=True)
    living_conditions = Column(Text, nullable=True)
    description = Column(Text, nullable=False)
    status = Column(String(32), default="Pending", nullable=False, index=True)
    urgency_score = Column(Float, default=0.0, nullable=False, index=True)
    priority_level = Column(String(24), default="Moderate", nullable=False)
    urgency_breakdown = Column(JSON, nullable=True)
    urgency_reasons = Column(JSON, nullable=True)
    urgency_overridden = Column(Boolean, default=False, nullable=False)
    override_reason = Column(Text, nullable=True)
    overridden_by = Column(String(32), nullable=True)
    ai_summary = Column(Text, nullable=True)
    weather_temp_c = Column(Float, nullable=True)
    weather_condition = Column(String(80), nullable=True)
    is_demo = Column(Boolean, default=True, nullable=False)
    submitted_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False)

    organisation = relationship("Organisation")


class Allocation(Base):
    __tablename__ = "allocations"

    allocation_id = Column(String(32), primary_key=True, index=True)
    request_id = Column(String(32), ForeignKey("relief_requests.request_id"), nullable=False, index=True)
    inventory_id = Column(String(32), ForeignKey("inventory.inventory_id"), nullable=False, index=True)
    source_org_id = Column(String(32), ForeignKey("organisations.org_id"), nullable=False)
    target_org_id = Column(String(32), ForeignKey("organisations.org_id"), nullable=True)
    category = Column(String(64), nullable=False)
    recommended_quantity = Column(Integer, nullable=False)
    approved_quantity = Column(Integer, default=0, nullable=False)
    matching_score = Column(Float, nullable=False)
    estimated_distance_km = Column(Float, nullable=False)
    explanation = Column(Text, nullable=False)
    unmet_demand_after = Column(Integer, default=0, nullable=False)
    status = Column(String(32), default="Recommended", nullable=False, index=True)
    approved_by = Column(String(32), nullable=True)
    is_demo = Column(Boolean, default=True, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False)

    relief_request = relationship("ReliefRequest")
    inventory_item = relationship("Inventory")


class ResourceTransfer(Base):
    __tablename__ = "resource_transfers"

    transfer_id = Column(String(32), primary_key=True, index=True)
    source_org_id = Column(String(32), ForeignKey("organisations.org_id"), nullable=False, index=True)
    target_org_id = Column(String(32), ForeignKey("organisations.org_id"), nullable=False, index=True)
    inventory_id = Column(String(32), ForeignKey("inventory.inventory_id"), nullable=False)
    category = Column(String(64), nullable=False)
    quantity = Column(Integer, nullable=False)
    matching_score = Column(Float, default=0.0, nullable=False)
    estimated_distance_km = Column(Float, default=0.0, nullable=False)
    reason = Column(Text, nullable=False)
    status = Column(String(32), default="Recommended", nullable=False, index=True)
    requested_by = Column(String(32), nullable=True)
    approved_by = Column(String(32), nullable=True)
    is_demo = Column(Boolean, default=True, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False)


class Volunteer(Base):
    __tablename__ = "volunteers"

    volunteer_id = Column(String(32), primary_key=True, index=True)
    user_id = Column(String(32), ForeignKey("users.user_id"), unique=True, nullable=False)
    org_id = Column(String(32), ForeignKey("organisations.org_id"), nullable=True)
    area_code = Column(String(32), nullable=False, index=True)
    vehicle_type = Column(String(64), default="Relief Van", nullable=False)
    capacity_units = Column(Integer, default=200, nullable=False)
    availability_status = Column(String(32), default="available", nullable=False, index=True)
    completed_deliveries = Column(Integer, default=0, nullable=False)
    latitude = Column(Float, nullable=True)
    longitude = Column(Float, nullable=True)
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)

    user = relationship("User")


class Delivery(Base):
    __tablename__ = "deliveries"

    delivery_id = Column(String(32), primary_key=True, index=True)
    allocation_id = Column(String(32), ForeignKey("allocations.allocation_id"), nullable=True)
    transfer_id = Column(String(32), ForeignKey("resource_transfers.transfer_id"), nullable=True)
    donation_id = Column(String(32), ForeignKey("donations.donation_id"), nullable=True)
    source_org_id = Column(String(32), ForeignKey("organisations.org_id"), nullable=True)
    target_org_id = Column(String(32), ForeignKey("organisations.org_id"), nullable=True)
    volunteer_id = Column(String(32), ForeignKey("volunteers.volunteer_id"), nullable=True, index=True)
    category = Column(String(64), nullable=False)
    quantity = Column(Integer, nullable=False)
    pickup_location = Column(String(255), nullable=False)
    dropoff_location = Column(String(255), nullable=False)
    status = Column(String(40), default="Pending Assignment", nullable=False, index=True)
    evidence_url = Column(String(512), nullable=True)
    beneficiary_confirmed = Column(Boolean, default=False, nullable=False)
    notes = Column(Text, nullable=True)
    timeline = Column(JSON, default=list, nullable=False)
    is_demo = Column(Boolean, default=True, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False)


class QRVerificationToken(Base):
    __tablename__ = "qr_verification_tokens"

    token_id = Column(String(32), primary_key=True, index=True)
    delivery_id = Column(String(32), ForeignKey("deliveries.delivery_id"), nullable=False, index=True)
    token_hash = Column(String(128), unique=True, nullable=False, index=True)
    qr_payload = Column(Text, nullable=False)
    step_type = Column(String(32), default="delivery", nullable=False)
    issued_by = Column(String(32), nullable=False)
    expires_at = Column(DateTime(timezone=True), nullable=False)
    used_at = Column(DateTime(timezone=True), nullable=True)
    used_by = Column(String(32), nullable=True)
    is_used = Column(Boolean, default=False, nullable=False, index=True)
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)


class WeatherSnapshot(Base):
    __tablename__ = "weather_snapshots"

    snapshot_id = Column(String(32), primary_key=True, index=True)
    area_code = Column(String(32), nullable=False, index=True)
    area_name = Column(String(120), nullable=False)
    latitude = Column(Float, nullable=False)
    longitude = Column(Float, nullable=False)
    temperature_c = Column(Float, nullable=False)
    feels_like_c = Column(Float, nullable=False)
    wind_speed_kmh = Column(Float, nullable=False)
    precipitation_mm = Column(Float, default=0.0, nullable=False)
    min_forecast_temp_c = Column(Float, nullable=False)
    cold_wave_risk = Column(String(32), nullable=False)
    risk_score = Column(Float, nullable=False)
    is_official_warning = Column(Boolean, default=False, nullable=False)
    advisory_note = Column(Text, nullable=False)
    source = Column(String(64), default="open-meteo", nullable=False)
    recorded_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)


class Notification(Base):
    __tablename__ = "notifications"

    notification_id = Column(String(32), primary_key=True, index=True)
    user_id = Column(String(32), ForeignKey("users.user_id"), nullable=True, index=True)
    role_target = Column(String(32), nullable=True, index=True)
    title = Column(String(180), nullable=False)
    message = Column(Text, nullable=False)
    category = Column(String(40), default="system", nullable=False)
    severity = Column(String(24), default="info", nullable=False)
    is_read = Column(Boolean, default=False, nullable=False)
    related_entity_id = Column(String(32), nullable=True)
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)


class AIRecommendation(Base):
    __tablename__ = "ai_recommendations"

    recommendation_id = Column(String(32), primary_key=True, index=True)
    entity_type = Column(String(40), nullable=False, index=True)
    entity_id = Column(String(32), nullable=False, index=True)
    summary = Column(Text, nullable=False)
    explanation = Column(Text, nullable=False)
    confidence = Column(Float, default=0.88, nullable=False)
    model_used = Column(String(80), default="gemini-3.5-flash-lite", nullable=False)
    status = Column(String(24), default="pending", nullable=False)
    reviewed_by = Column(String(32), nullable=True)
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)


class AuditLog(Base):
    __tablename__ = "audit_logs"

    log_id = Column(String(36), primary_key=True, index=True)
    actor_id = Column(String(32), nullable=True, index=True)
    actor_email = Column(String(160), nullable=True)
    actor_role = Column(String(32), nullable=True)
    action = Column(String(100), nullable=False, index=True)
    entity_type = Column(String(48), nullable=False)
    entity_id = Column(String(48), nullable=True)
    details = Column(JSON, nullable=True)
    ip_address = Column(String(64), nullable=True)
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)


class SystemSetting(Base):
    __tablename__ = "system_settings"

    key = Column(String(64), primary_key=True)
    value = Column(JSON, nullable=False)
    updated_by = Column(String(32), nullable=True)
    updated_at = Column(DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False)


class Complaint(Base):
    __tablename__ = "complaints"

    complaint_id = Column(String(32), primary_key=True, index=True)
    reporter_id = Column(String(32), ForeignKey("users.user_id"), nullable=False)
    subject = Column(String(180), nullable=False)
    description = Column(Text, nullable=False)
    related_entity_id = Column(String(32), nullable=True)
    status = Column(String(32), default="Open", nullable=False)
    resolution_note = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)


class ScheduledJobLock(Base):
    __tablename__ = "scheduled_job_locks"

    job_name = Column(String(80), primary_key=True)
    last_run_at = Column(DateTime(timezone=True), nullable=True)
    locked_until = Column(DateTime(timezone=True), nullable=True)
    last_status = Column(String(32), default="idle", nullable=False)
    details = Column(JSON, nullable=True)
