"""Idempotent seed service creating realistic demo data for Area A, Area B, and Area C."""

from datetime import date, datetime, timedelta, timezone
from sqlalchemy.orm import Session

from app.algorithms.warmth_os import calculate_urgency_score, classify_cold_wave_risk
from app.middleware.security import hash_password
from app.models.entities import (
    Allocation,
    AuditLog,
    Complaint,
    Delivery,
    Donation,
    Inventory,
    Notification,
    Organisation,
    PasswordResetToken,
    QRVerificationToken,
    RefreshToken,
    ReliefRequest,
    ResourceTransfer,
    ScheduledJobLock,
    SystemSetting,
    User,
    Volunteer,
    WeatherSnapshot,
)


DEMO_ACCOUNTS = [
    {
        "user_id": "USR-DONOR-01",
        "email": "donor@frostlink.demo",
        "full_name": "Aarav Mehta (Demo Donor)",
        "role": "donor",
        "org_id": None,
        "area_code": "AREA-C",
        "phone": "+91-98000-10001",
    },
    {
        "user_id": "USR-NGO-A",
        "email": "ngo.areaa@frostlink.demo",
        "full_name": "Priya Nair (Area A Relief Lead)",
        "role": "ngo",
        "org_id": "ORG-AREA-A",
        "area_code": "AREA-A",
        "phone": "+91-98000-10002",
    },
    {
        "user_id": "USR-NGO-C",
        "email": "ngo.areac@frostlink.demo",
        "full_name": "Rohan Kapoor (Area C Hub Lead)",
        "role": "ngo",
        "org_id": "ORG-AREA-C",
        "area_code": "AREA-C",
        "phone": "+91-98000-10003",
    },
    {
        "user_id": "USR-SHELTER-A",
        "email": "shelter@frostlink.demo",
        "full_name": "Meera Sharma (Area A Shelter Coordinator)",
        "role": "beneficiary",
        "org_id": "ORG-SHL-A",
        "area_code": "AREA-A",
        "phone": "+91-98000-10004",
    },
    {
        "user_id": "USR-VOL-01",
        "email": "volunteer@frostlink.demo",
        "full_name": "Kabir Singh (Demo Relief Driver)",
        "role": "volunteer",
        "org_id": "ORG-AREA-C",
        "area_code": "AREA-C",
        "phone": "+91-98000-10005",
    },
    {
        "user_id": "USR-ADMIN-01",
        "email": "admin@frostlink.demo",
        "full_name": "Dr. Ananya Rao (FrostLink System Admin)",
        "role": "admin",
        "org_id": None,
        "area_code": "AREA-C",
        "phone": "+91-98000-10000",
    },
]


def seed_demo_data(db: Session, force_reset: bool = False) -> bool:
    """Seed the Area A / B / C hackathon demonstration dataset if empty or forced."""
    if not force_reset and db.query(User).count() > 0:
        return False

    if force_reset:
        for model in [
            AuditLog,
            Notification,
            Complaint,
            QRVerificationToken,
            Delivery,
            ResourceTransfer,
            Allocation,
            ReliefRequest,
            Inventory,
            Donation,
            Volunteer,
            WeatherSnapshot,
            RefreshToken,
            PasswordResetToken,
            ScheduledJobLock,
            User,
            Organisation,
            SystemSetting,
        ]:
            db.query(model).delete()
        db.commit()

    now = datetime.now(timezone.utc)
    demo_pw_hash = hash_password("FrostDemo123!")

    # 1. Organisations: Area A, Area B, Area C + Area A Shelter
    orgs = [
        Organisation(
            org_id="ORG-AREA-A",
            name="North Valley Relief NGO (Area A · Demo)",
            org_type="ngo",
            area_code="AREA-A",
            area_name="Area A – North Valley",
            address="Sector 4 Relief Base, North Valley (Demo Location)",
            latitude=34.0837,
            longitude=74.7973,
            capacity=600,
            safety_stock_units=50,
            verified=True,
            transport_available=True,
            contact_email="ngo.areaa@frostlink.demo",
            is_demo=True,
        ),
        Organisation(
            org_id="ORG-AREA-B",
            name="East Ridge Humanitarian Org (Area B · Demo)",
            org_type="ngo",
            area_code="AREA-B",
            area_name="Area B – East Ridge",
            address="Ridgeway Community Depot, East Ridge (Demo Location)",
            latitude=31.1048,
            longitude=77.1734,
            capacity=500,
            safety_stock_units=100,
            verified=True,
            transport_available=True,
            contact_email="ngo.areab@frostlink.demo",
            is_demo=True,
        ),
        Organisation(
            org_id="ORG-AREA-C",
            name="Central Logistics Aid Hub (Area C · Demo)",
            org_type="ngo",
            area_code="AREA-C",
            area_name="Area C – Central Hub",
            address="Central Winter Warehouse, Foothills (Demo Location)",
            latitude=30.3165,
            longitude=78.0322,
            capacity=1200,
            safety_stock_units=250,
            verified=True,
            transport_available=True,
            contact_email="ngo.areac@frostlink.demo",
            is_demo=True,
        ),
        Organisation(
            org_id="ORG-SHL-A",
            name="North Valley Community Shelter (Area A · Demo)",
            org_type="shelter",
            area_code="AREA-A",
            area_name="Area A – North Valley",
            address="Temporary Heated Tent Zone, North Valley (Demo Location)",
            latitude=34.0910,
            longitude=74.8050,
            capacity=450,
            safety_stock_units=20,
            verified=True,
            transport_available=False,
            contact_email="shelter@frostlink.demo",
            is_demo=True,
        ),
    ]
    db.add_all(orgs)
    db.flush()

    # 2. Demo Users across all 5 roles
    for acc in DEMO_ACCOUNTS:
        db.add(
            User(
                user_id=acc["user_id"],
                email=acc["email"],
                full_name=acc["full_name"],
                password_hash=demo_pw_hash,
                role=acc["role"],
                org_id=acc["org_id"],
                area_code=acc["area_code"],
                phone=acc["phone"],
                is_active=True,
                is_verified=True,
                is_demo=True,
            )
        )
    db.flush()

    # 3. Volunteer profile
    db.add(
        Volunteer(
            volunteer_id="VOL-001",
            user_id="USR-VOL-01",
            org_id="ORG-AREA-C",
            area_code="AREA-C",
            vehicle_type="4x4 Winter Relief Van",
            capacity_units=300,
            availability_status="available",
            completed_deliveries=14,
            latitude=30.3165,
            longitude=78.0322,
        )
    )
    db.flush()

    # 4. Weather Snapshots for Area A, B, C
    weather_configs = [
        ("AREA-A", "Area A – North Valley", 34.0837, 74.7973, -5.4, -10.8, 24.0, 3.2, -8.5),
        ("AREA-B", "Area B – East Ridge", 31.1048, 77.1734, 0.8, -3.1, 14.0, 0.4, -2.0),
        ("AREA-C", "Area C – Central Hub", 30.3165, 78.0322, 5.2, 3.4, 9.5, 0.0, 2.1),
    ]
    for code, name, lat, lon, temp, feels, wind, precip, min_fc in weather_configs:
        risk_lvl, risk_score, note = classify_cold_wave_risk(temp, min_fc, wind)
        db.add(
            WeatherSnapshot(
                snapshot_id=f"WTH-{code}",
                area_code=code,
                area_name=name,
                latitude=lat,
                longitude=lon,
                temperature_c=temp,
                feels_like_c=feels,
                wind_speed_kmh=wind,
                precipitation_mm=precip,
                min_forecast_temp_c=min_fc,
                cold_wave_risk=risk_lvl,
                risk_score=risk_score,
                is_official_warning=False,
                advisory_note=note,
                source="demo-weather-seed",
                recorded_at=now,
            )
        )

    # 5. Inventory matching the Hackathon Demo Scenario (Area A: 80, Area B: 250, Area C: 400 with 250 safety stock = 150 surplus)
    near_expiry = (date.today() + timedelta(days=6)).isoformat()
    safe_expiry = (date.today() + timedelta(days=120)).isoformat()
    expired_date = (date.today() - timedelta(days=2)).isoformat()

    inventories = [
        Inventory(
            inventory_id="INV-AREA-A-BLK",
            org_id="ORG-AREA-A",
            item_name="Heavy Thermal Wool Blankets (Demo)",
            category="Blankets",
            quantity_total=80,
            quantity_available=80,
            quantity_reserved=0,
            safety_stock=50,
            condition="New",
            status="available",
            is_demo=True,
        ),
        Inventory(
            inventory_id="INV-AREA-B-BLK",
            org_id="ORG-AREA-B",
            item_name="Fleece Shelter Blankets (Demo)",
            category="Blankets",
            quantity_total=250,
            quantity_available=250,
            quantity_reserved=0,
            safety_stock=100,
            condition="New",
            status="available",
            is_demo=True,
        ),
        Inventory(
            inventory_id="INV-AREA-C-BLK",
            org_id="ORG-AREA-C",
            item_name="High-Altitude Thermal Blankets (Demo)",
            category="Blankets",
            quantity_total=400,
            quantity_available=400,
            quantity_reserved=0,
            safety_stock=250,
            condition="New",
            status="available",
            is_demo=True,
        ),
        Inventory(
            inventory_id="INV-AREA-C-JKT",
            org_id="ORG-AREA-C",
            item_name="Insulated Winter Parkas (Demo)",
            category="Jackets",
            quantity_total=180,
            quantity_available=180,
            quantity_reserved=0,
            safety_stock=60,
            condition="New",
            status="available",
            is_demo=True,
        ),
        Inventory(
            inventory_id="INV-AREA-C-KIT",
            org_id="ORG-AREA-C",
            item_name="Family Winter Emergency Kits (Demo)",
            category="Winter kits",
            quantity_total=120,
            quantity_available=120,
            quantity_reserved=0,
            safety_stock=40,
            condition="New",
            status="available",
            is_demo=True,
        ),
        Inventory(
            inventory_id="INV-AREA-B-FOOD",
            org_id="ORG-AREA-B",
            item_name="High-Energy Dry Ration Packs (Demo · Near Expiry)",
            category="Packaged food",
            quantity_total=90,
            quantity_available=90,
            quantity_reserved=0,
            safety_stock=10,
            condition="Packaged",
            expiry_date=near_expiry,
            status="available",
            is_demo=True,
        ),
        Inventory(
            inventory_id="INV-AREA-A-FOOD-SAFE",
            org_id="ORG-AREA-A",
            item_name="Fortified Soup & Grain Kits (Demo)",
            category="Packaged food",
            quantity_total=65,
            quantity_available=65,
            quantity_reserved=0,
            safety_stock=15,
            condition="Packaged",
            expiry_date=safe_expiry,
            status="available",
            is_demo=True,
        ),
        Inventory(
            inventory_id="INV-AREA-B-EXP",
            org_id="ORG-AREA-B",
            item_name="Quarantined Dairy Ration Batch (Demo · Expired)",
            category="Packaged food",
            quantity_total=15,
            quantity_available=15,
            quantity_reserved=0,
            safety_stock=0,
            condition="Packaged",
            expiry_date=expired_date,
            status="expired",
            is_demo=True,
        ),
    ]
    db.add_all(inventories)

    # 6. Relief Requests (Area A: 400 people, 80 blankets -> shortage 320, High/Critical; Area B: 350 people, 250 blankets -> shortage 100, Moderate)
    sub_a = now - timedelta(hours=18)
    urg_a = calculate_urgency_score(
        temperature_c=-5.4,
        wind_speed_kmh=24.0,
        min_forecast_temp_c=-8.5,
        required_quantity=400,
        available_supplies=80,
        fulfilled_quantity=0,
        vulnerability_level="Critical",
        shelter_availability="Limited",
        submitted_at=sub_a,
        people_affected=400,
        now=now,
    )

    sub_b = now - timedelta(hours=6)
    urg_b = calculate_urgency_score(
        temperature_c=0.8,
        wind_speed_kmh=14.0,
        min_forecast_temp_c=-2.0,
        required_quantity=350,
        available_supplies=250,
        fulfilled_quantity=0,
        vulnerability_level="Moderate",
        shelter_availability="Adequate",
        submitted_at=sub_b,
        people_affected=350,
        now=now,
    )

    sub_a_jackets = now - timedelta(hours=10)
    urg_a_jackets = calculate_urgency_score(
        temperature_c=-5.4,
        wind_speed_kmh=24.0,
        min_forecast_temp_c=-8.5,
        required_quantity=120,
        available_supplies=30,
        fulfilled_quantity=0,
        vulnerability_level="High",
        shelter_availability="Limited",
        submitted_at=sub_a_jackets,
        people_affected=120,
        now=now,
    )

    requests = [
        ReliefRequest(
            request_id="REQ-AREA-A",
            requester_id="USR-SHELTER-A",
            org_id="ORG-AREA-A",
            area_code="AREA-A",
            area_name="Area A – North Valley",
            latitude=34.0837,
            longitude=74.7973,
            people_affected=400,
            category="Blankets",
            required_quantity=400,
            fulfilled_quantity=0,
            available_supplies=80,
            shelter_availability="Limited",
            vulnerability_level="Critical",
            vulnerability_details="Aggregate demographic note (demo): 42% elderly and young children in temporary heated tents.",
            living_conditions="Sub-zero night temperatures with partial tent insulation.",
            description="[Demo Data] Area A requires 400 thermal blankets for 400 displaced residents; only 80 blankets available locally (320 blanket shortage).",
            status="Verified",
            urgency_score=urg_a["urgency_score"],
            priority_level=urg_a["priority_level"],
            urgency_breakdown=urg_a["urgency_breakdown"],
            urgency_reasons=urg_a["urgency_reasons"],
            ai_summary="[Demo WarmthOS Summary] Area A reports 400 people needing 320 additional blankets at -5.4°C. Cold-wave exposure and limited shelter drive critical urgency.",
            weather_temp_c=-5.4,
            weather_condition="Cold Wave · -5.4°C (Forecast -8.5°C)",
            is_demo=True,
            submitted_at=sub_a,
        ),
        ReliefRequest(
            request_id="REQ-AREA-B",
            requester_id="USR-SHELTER-A",
            org_id="ORG-AREA-B",
            area_code="AREA-B",
            area_name="Area B – East Ridge",
            latitude=31.1048,
            longitude=77.1734,
            people_affected=350,
            category="Blankets",
            required_quantity=350,
            fulfilled_quantity=0,
            available_supplies=250,
            shelter_availability="Adequate",
            vulnerability_level="Moderate",
            vulnerability_details="Aggregate demographic note (demo): 350 residents in brick community shelter.",
            living_conditions="Heated indoor community shelter with 100-blanket gap before nightfall.",
            description="[Demo Data] Area B houses 350 people with 250 blankets on hand; 100 additional blankets requested.",
            status="Verified",
            urgency_score=urg_b["urgency_score"],
            priority_level=urg_b["priority_level"],
            urgency_breakdown=urg_b["urgency_breakdown"],
            urgency_reasons=urg_b["urgency_reasons"],
            ai_summary="[Demo WarmthOS Summary] Area B reports 350 people needing 100 additional blankets at 0.8°C. Adequate shelter moderates overall urgency.",
            weather_temp_c=0.8,
            weather_condition="Chilly · 0.8°C (Forecast -2.0°C)",
            is_demo=True,
            submitted_at=sub_b,
        ),
        ReliefRequest(
            request_id="REQ-AREA-A-JKT",
            requester_id="USR-SHELTER-A",
            org_id="ORG-AREA-A",
            area_code="AREA-A",
            area_name="Area A – North Valley",
            latitude=34.0837,
            longitude=74.7973,
            people_affected=120,
            category="Jackets",
            required_quantity=120,
            fulfilled_quantity=0,
            available_supplies=30,
            shelter_availability="Limited",
            vulnerability_level="High",
            vulnerability_details="Outdoor transit workers and exposed camp households (demo aggregate).",
            living_conditions="Wind chill -10.8°C requiring insulated outer garments.",
            description="[Demo Data] Urgent winter jacket request for 120 exposed residents in North Valley.",
            status="Verified",
            urgency_score=urg_a_jackets["urgency_score"],
            priority_level=urg_a_jackets["priority_level"],
            urgency_breakdown=urg_a_jackets["urgency_breakdown"],
            urgency_reasons=urg_a_jackets["urgency_reasons"],
            ai_summary="[Demo WarmthOS Summary] Area A needs 90 more insulated jackets due to -10.8°C wind chill.",
            weather_temp_c=-5.4,
            weather_condition="Cold Wave · -5.4°C",
            is_demo=True,
            submitted_at=sub_a_jackets,
        ),
    ]
    db.add_all(requests)

    # 7. Sample Donations in lifecycle
    donations = [
        Donation(
            donation_id="DON-1001",
            donor_id="USR-DONOR-01",
            target_org_id="ORG-AREA-C",
            title="50 Thermal Fleece Blankets (Demo)",
            category="Blankets",
            ai_suggested_category="Blankets",
            ai_confidence=95.4,
            quantity=50,
            condition="New",
            description="Sealed packs of double-layer fleece blankets.",
            pickup_location="14 Maple Avenue, Area C (Demo Address)",
            area_code="AREA-C",
            availability_date=date.today().isoformat(),
            status="Delivered",
            is_demo=True,
        ),
        Donation(
            donation_id="DON-1002",
            donor_id="USR-DONOR-01",
            target_org_id="ORG-AREA-C",
            title="30 Winter Wool Sweaters (Demo)",
            category="Sweaters",
            ai_suggested_category="Sweaters",
            ai_confidence=91.8,
            quantity=30,
            condition="Gently Used",
            description="Clean, sorted adult and youth sweaters.",
            pickup_location="22 Cedar Lane, Area C (Demo Address)",
            area_code="AREA-C",
            availability_date=date.today().isoformat(),
            status="Collection Scheduled",
            scheduled_collection_at=(now + timedelta(hours=4)).isoformat(),
            is_demo=True,
        ),
    ]
    db.add_all(donations)
    db.flush()

    # 8. Historical completed delivery for analytics & donor impact visibility
    db.add(
        Delivery(
            delivery_id="DEL-1000",
            donation_id="DON-1001",
            source_org_id="ORG-AREA-C",
            target_org_id="ORG-AREA-A",
            volunteer_id="VOL-001",
            category="Blankets",
            quantity=50,
            pickup_location="Central Logistics Aid Hub (Area C)",
            dropoff_location="North Valley Relief NGO (Area A)",
            status="Delivered",
            beneficiary_confirmed=True,
            notes="Demo completed winter delivery verified by QR token.",
            timeline=[
                {"event": "Assigned", "status": "Assigned", "timestamp": (now - timedelta(days=1)).isoformat(), "actor_role": "ngo", "note": "Assigned to Kabir Singh"},
                {"event": "QR Verified (Delivery)", "status": "Delivered", "timestamp": (now - timedelta(hours=16)).isoformat(), "actor_role": "beneficiary", "note": "Confirmed on arrival"},
            ],
            is_demo=True,
        )
    )

    # 9. System setting (Emergency Mode initially off, toggleable by NGO/Admin)
    db.add(SystemSetting(key="emergency_mode", value={"enabled": False, "reason": "Normal winter monitoring"}))

    # 10. Initial Notifications & Complaint
    db.add_all(
        [
            Notification(
                notification_id="NTF-DEMO-01",
                role_target="ngo",
                title="Cold-Wave Alert: Area A North Valley (-5.4°C)",
                message="WarmthOS raised Area A urgency to Critical/High. AidSync identified 150 transferable blankets in Area C.",
                category="weather",
                severity="critical",
                related_entity_id="REQ-AREA-A",
            ),
            Notification(
                notification_id="NTF-DEMO-02",
                role_target="ngo",
                title="Near-Expiry Ration Alert (6 Days Left)",
                message="90 High-Energy Dry Ration Packs in Area B expire in 6 days. Prioritize FEFO dispatch.",
                category="expiry",
                severity="warning",
                related_entity_id="INV-AREA-B-FOOD",
            ),
            Notification(
                notification_id="NTF-DEMO-03",
                user_id="USR-DONOR-01",
                title="Impact Confirmed: DON-1001 Delivered",
                message="Your 50 Thermal Fleece Blankets reached North Valley Relief NGO safely.",
                category="delivery",
                severity="info",
                related_entity_id="DEL-1000",
            ),
        ]
    )

    db.add(
        Complaint(
            complaint_id="CMP-1001",
            reporter_id="USR-SHELTER-A",
            subject="Delayed transport dispatch at mountain pass (Demo)",
            description="Evening fog delayed volunteer pickup window by 45 minutes; requesting priority snow-chain van.",
            related_entity_id="DEL-1000",
            status="Resolved",
            resolution_note="Assigned 4x4 Winter Relief Van for Area A corridor.",
        )
    )

    db.add(
        AuditLog(
            log_id="AUD-SEED-001",
            actor_id="USR-ADMIN-01",
            actor_email="admin@frostlink.demo",
            actor_role="admin",
            action="DEMO_DATASET_INITIALIZED",
            entity_type="System",
            entity_id="FROSTLINK",
            details={"mode": "DEMO_MODE", "areas": ["AREA-A", "AREA-B", "AREA-C"]},
        )
    )

    db.commit()
    return True
