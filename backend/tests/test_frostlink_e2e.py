"""Unit and integration tests for WarmthOS, AidSync, Inventory Consistency, RBAC, and QR Replay Prevention."""

from datetime import datetime, timezone
import json
from pathlib import Path
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.algorithms.aid_sync import reserve_inventory_atomic
from app.algorithms.warmth_os import calculate_urgency_score
from app.config.database import Base, get_db
from app.main import create_app
from app.services.seed_service import seed_demo_data


@pytest.fixture()
def client(tmp_path: Path):
    db_file = tmp_path / "test_frostlink.db"
    engine = create_engine(f"sqlite:///{db_file}", connect_args={"check_same_thread": False})
    TestingSession = sessionmaker(autocommit=False, autoflush=False, bind=engine, future=True)
    Base.metadata.create_all(bind=engine)

    seed_session = TestingSession()
    seed_demo_data(seed_session, force_reset=True)
    seed_session.close()

    def override_get_db():
        db = TestingSession()
        try:
            yield db
        finally:
            db.close()

    app = create_app()
    app.dependency_overrides[get_db] = override_get_db
    app.state.testing_session = TestingSession
    with TestClient(app) as c:
        yield c


def _login(client: TestClient, email: str, password: str = "FrostDemo123!") -> dict:
    resp = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert resp.status_code == 200, resp.text
    token = resp.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def test_warmth_os_weights_and_priority():
    now = datetime.now(timezone.utc)
    res = calculate_urgency_score(
        temperature_c=-10.0,
        wind_speed_kmh=30.0,
        min_forecast_temp_c=-13.0,
        required_quantity=400,
        available_supplies=0,
        fulfilled_quantity=0,
        vulnerability_level="Critical",
        shelter_availability="None",
        submitted_at=now,
        people_affected=500,
        now=now,
    )
    assert res["urgency_score"] >= 80.0
    assert res["priority_level"] == "Critical"
    weights = res["urgency_breakdown"]["weights"]
    assert abs(sum(weights.values()) - 1.0) < 1e-6


def test_rbac_blocks_donor_from_ngo_actions(client: TestClient):
    donor_headers = _login(client, "donor@frostlink.demo")
    resp = client.post("/api/v1/matching/recommend", json={}, headers=donor_headers)
    assert resp.status_code == 403


def test_safety_stock_and_atomic_reservation_consistency(client: TestClient):
    ngo_headers = _login(client, "ngo.areac@frostlink.demo")

    # Attempt to transfer 200 blankets from Area C (400 available, 250 safety stock -> max 150)
    bad_trf = client.post(
        "/api/v1/transfers",
        json={
            "source_org_id": "ORG-AREA-C",
            "target_org_id": "ORG-AREA-A",
            "inventory_id": "INV-AREA-C-BLK",
            "quantity": 200,
            "reason": "Testing safety stock protection",
        },
        headers=ngo_headers,
    )
    assert bad_trf.status_code == 409

    # Direct atomic reservation guard prevents negative inventory
    SessionCls = client.app.state.testing_session
    db = SessionCls()
    try:
        with pytest.raises(ValueError):
            reserve_inventory_atomic(db, "INV-AREA-A-BLK", 999)
        # Expired food batch is blocked
        with pytest.raises(ValueError):
            reserve_inventory_atomic(db, "INV-AREA-B-EXP", 5)
    finally:
        db.close()


def test_full_hackathon_area_abc_workflow_and_qr_replay_prevention(client: TestClient):
    ngo_c_headers = _login(client, "ngo.areac@frostlink.demo")
    ngo_a_headers = _login(client, "ngo.areaa@frostlink.demo")
    vol_headers = _login(client, "volunteer@frostlink.demo")

    # 1. Cold wave increases Area A urgency via WarmthOS simulation (-11C)
    urg_resp = client.post(
        "/api/v1/requests/REQ-AREA-A/calculate-urgency",
        json={"simulate_temp_c": -11.0},
        headers=ngo_a_headers,
    )
    assert urg_resp.status_code == 200
    assert urg_resp.json()["urgency_score"] >= 75.0

    # 2. AidSync identifies 150 blanket surplus in Area C and 320 shortage in Area A
    rec_resp = client.get("/api/v1/transfers/recommended", headers=ngo_c_headers)
    assert rec_resp.status_code == 200
    recs = rec_resp.json()["recommended_transfers"]
    area_c_to_a = [
        r for r in recs
        if r["source_org_id"] == "ORG-AREA-C" and r["target_org_id"] == "ORG-AREA-A" and r["category"] == "Blankets"
    ]
    assert len(area_c_to_a) == 1
    assert area_c_to_a[0]["recommended_quantity"] == 150

    # 3. Create and approve transfer (reserves inventory)
    create_trf = client.post(
        "/api/v1/transfers",
        json={
            "source_org_id": "ORG-AREA-C",
            "target_org_id": "ORG-AREA-A",
            "inventory_id": "INV-AREA-C-BLK",
            "quantity": 150,
            "reason": "Cold-wave emergency redistribution to Area A",
        },
        headers=ngo_c_headers,
    )
    assert create_trf.status_code == 201
    transfer_id = create_trf.json()["transfer_id"]

    approve_trf = client.patch(f"/api/v1/transfers/{transfer_id}/approve", headers=ngo_c_headers)
    assert approve_trf.status_code == 200
    assert approve_trf.json()["status"] == "Reserved"

    # Check Area C inventory reserved=150, available=250 (safety stock preserved!)
    inv_c = [i for i in client.get("/api/v1/inventory", headers=ngo_c_headers).json() if i["inventory_id"] == "INV-AREA-C-BLK"][0]
    assert inv_c["quantity_available"] == 250
    assert inv_c["quantity_reserved"] == 150

    # 4. Volunteer accepts delivery assignment
    deliveries = client.get("/api/v1/deliveries", headers=vol_headers).json()
    trf_delivery = [d for d in deliveries if d["transfer_id"] == transfer_id][0]
    delivery_id = trf_delivery["delivery_id"]

    accept_del = client.patch(
        f"/api/v1/deliveries/{delivery_id}/status",
        json={"status": "Assigned"},
        headers=vol_headers,
    )
    assert accept_del.status_code == 200
    assert accept_del.json()["status"] == "Assigned"

    # 5. Generate QR code for delivery confirmation
    qr_resp = client.post(
        f"/api/v1/deliveries/{delivery_id}/generate-qr",
        json={"step_type": "delivery"},
        headers=ngo_c_headers,
    )
    assert qr_resp.status_code == 200
    qr_payload = qr_resp.json()["qr_payload"]
    assert qr_resp.json()["qr_image_base64"].startswith("data:image/png;base64,")

    # 6. Tampered QR signature must fail
    tampered = json.loads(qr_payload)
    tampered["sig"] = "0" * 64
    bad_qr = client.post(
        "/api/v1/deliveries/verify-qr",
        json={"qr_payload": json.dumps(tampered)},
        headers=ngo_a_headers,
    )
    assert bad_qr.status_code == 400

    # 7. Receiving NGO verifies valid QR -> inventory & Area A unmet demand reconcile automatically
    verify_ok = client.post(
        "/api/v1/deliveries/verify-qr",
        json={"qr_payload": qr_payload, "notes": "Received 150 blankets at North Valley"},
        headers=ngo_a_headers,
    )
    assert verify_ok.status_code == 200
    assert verify_ok.json()["new_delivery_status"] == "Delivered"

    # 8. Replay same QR token -> must be blocked (409 Conflict)
    replay_resp = client.post(
        "/api/v1/deliveries/verify-qr",
        json={"qr_payload": qr_payload},
        headers=ngo_a_headers,
    )
    assert replay_resp.status_code == 409

    # 9. Verify Area A relief request fulfilled_quantity updated to 150 (remaining unmet = 170)
    req_a = client.get("/api/v1/requests/REQ-AREA-A", headers=ngo_a_headers).json()
    assert req_a["fulfilled_quantity"] == 150
    assert req_a["status"] == "Partially Fulfilled"
    unmet = req_a["required_quantity"] - (req_a["available_supplies"] + req_a["fulfilled_quantity"])
    assert unmet == 170


def test_donation_classify_and_induct_to_inventory(client: TestClient):
    donor_headers = _login(client, "donor@frostlink.demo")
    ngo_headers = _login(client, "ngo.areac@frostlink.demo")

    cls_resp = client.post(
        "/api/v1/donations/classify-image",
        json={"filename": "winter_blankets_pack.jpg", "hint": "fleece blankets"},
        headers=donor_headers,
    )
    assert cls_resp.status_code == 200
    assert cls_resp.json()["suggested_category"] == "Blankets"
    assert cls_resp.json()["adapter_mode"] == "DEMO_MOCK_REKOGNITION"

    don_resp = client.post(
        "/api/v1/donations",
        json={
            "title": "60 Thermal Quilts",
            "category": "Blankets",
            "quantity": 60,
            "condition": "New",
            "pickup_location": "55 Pine Street, Area C",
            "area_code": "AREA-C",
            "availability_date": "2026-12-21",
        },
        headers=donor_headers,
    )
    assert don_resp.status_code == 201
    don_id = don_resp.json()["donation_id"]

    upd = client.patch(
        f"/api/v1/donations/{don_id}/status",
        json={"status": "In Inventory", "target_org_id": "ORG-AREA-C"},
        headers=ngo_headers,
    )
    assert upd.status_code == 200
    inv = client.get("/api/v1/inventory?org_id=ORG-AREA-C", headers=ngo_headers).json()
    assert any(i["source_donation_id"] == don_id and i["quantity_available"] == 60 for i in inv)
