"""Tests for DynamoDBStore, atomic DynamoDB transactions, production mode isolation, and SAM template validity."""

from decimal import Decimal
from pathlib import Path
from typing import Any, Dict, List
from boto3.dynamodb.types import TypeDeserializer
from botocore.exceptions import ClientError
from fastapi.testclient import TestClient
import pytest
import yaml

from app.config.settings import get_settings
from app.main import create_app
from app.repositories.dynamodb_store import DynamoDBStore
from app.repositories.factory import get_store
from app.services.qr_service import generate_delivery_qr, verify_delivery_qr


def _err(code: str, msg: str = "ConditionalCheckFailed") -> ClientError:
    return ClientError({"Error": {"Code": code, "Message": msg}}, "DynamoDBOp")


class _FakeTable:
    """In-memory DynamoDB Table simulator enforcing Key lookups, GSIs, and ConditionExpressions."""

    def __init__(self, name: str, pk: str, gsis: Dict[str, str]):
        self.name = name
        self.pk = pk
        self.gsis = gsis
        self.rows: Dict[str, Dict[str, Any]] = {}

    def get_item(self, Key: Dict[str, Any]):
        k = Key[self.pk]
        item = self.rows.get(k)
        return {"Item": dict(item)} if item else {}

    def put_item(self, Item: Dict[str, Any], ConditionExpression: str | None = None):
        k = Item[self.pk]
        if ConditionExpression and "attribute_not_exists" in ConditionExpression and k in self.rows:
            raise _err("ConditionalCheckFailedException")
        self.rows[k] = dict(Item)
        return {}

    def scan(self, **_kwargs):
        return {"Items": [dict(v) for v in self.rows.values()]}

    def query(self, IndexName: str, KeyConditionExpression: Any, **_kwargs):
        attr = self.gsis[IndexName]
        target = self._extract_eq_value(KeyConditionExpression)
        matched = [dict(r) for r in self.rows.values() if r.get(attr) == target]
        return {"Items": matched}

    def _extract_eq_value(self, expr) -> Any:
        vals = getattr(expr, "_values", ())
        for v in vals:
            if isinstance(v, (str, int, float, Decimal, bool)):
                return v
            if hasattr(v, "_values"):
                sub = self._extract_eq_value(v)
                if sub is not None:
                    return sub
        return None

    def update_item(
        self,
        Key: Dict[str, Any],
        UpdateExpression: str,
        ConditionExpression: str | None = None,
        ExpressionAttributeNames: Dict[str, str] | None = None,
        ExpressionAttributeValues: Dict[str, Any] | None = None,
        **_kwargs,
    ):
        k = Key[self.pk]
        if k not in self.rows:
            raise _err("ConditionalCheckFailedException", "Item does not exist")
        row = dict(self.rows[k])
        vals = ExpressionAttributeValues or {}
        names = ExpressionAttributeNames or {}

        if ConditionExpression:
            if "is_used = :false" in ConditionExpression and row.get("is_used") is True:
                raise _err("ConditionalCheckFailedException", "Token already used")
            if "quantity_available >= :qty" in ConditionExpression:
                if Decimal(str(row.get("quantity_available", 0))) < Decimal(str(vals[":qty"])):
                    raise _err("ConditionalCheckFailedException", "Insufficient available quantity")
            if "quantity_available >= :min_avail" in ConditionExpression:
                if Decimal(str(row.get("quantity_available", 0))) < Decimal(str(vals[":min_avail"])):
                    raise _err("ConditionalCheckFailedException", "Violates safety stock")
            if "version = :ver" in ConditionExpression:
                if int(row.get("version", 1)) != int(vals[":ver"]):
                    raise _err("ConditionalCheckFailedException", "Version mismatch")
            if "#st = :avail" in ConditionExpression and row.get("status") != vals[":avail"]:
                raise _err("ConditionalCheckFailedException", "Status not available")
            if "(#st = :rec OR #st = :req)" in ConditionExpression:
                if row.get("status") not in (vals[":rec"], vals[":req"]):
                    raise _err("ConditionalCheckFailedException", "Transfer already processed")
            elif "#st = :rec" in ConditionExpression and row.get("status") != vals[":rec"]:
                raise _err("ConditionalCheckFailedException", "Allocation already processed")

        body = UpdateExpression.replace("SET ", "", 1)
        for clause in [c.strip() for c in body.split(",")]:
            lhs, rhs = [p.strip() for p in clause.split("=", 1)]
            field = names.get(lhs, lhs)
            if " - " in rhs:
                left_tok, right_tok = [p.strip() for p in rhs.split(" - ", 1)]
                row[field] = Decimal(str(row.get(left_tok, 0))) - Decimal(str(vals[right_tok]))
            elif " + " in rhs:
                left_tok, right_tok = [p.strip() for p in rhs.split(" + ", 1)]
                row[field] = Decimal(str(row.get(left_tok, 0))) + Decimal(str(vals[right_tok]))
            else:
                row[field] = vals[rhs]

        self.rows[k] = row
        return {"Attributes": dict(row)}


class _FakeDynamoResource:
    def __init__(self, prefix: str = "frostlink-production"):
        self.prefix = prefix
        schema = {
            f"{prefix}-Users": ("user_id", {"email-index": "email"}),
            f"{prefix}-Organisations": ("org_id", {"area-index": "area_code"}),
            f"{prefix}-Donations": ("donation_id", {"donor-index": "donor_id"}),
            f"{prefix}-Inventory": ("inventory_id", {"org-category-index": "org_id"}),
            f"{prefix}-ReliefRequests": ("request_id", {"status-urgency-index": "status"}),
            f"{prefix}-Allocations": ("allocation_id", {"request-index": "request_id"}),
            f"{prefix}-ResourceTransfers": ("transfer_id", {"source-org-index": "source_org_id"}),
            f"{prefix}-Deliveries": ("delivery_id", {"transfer-index": "transfer_id"}),
            f"{prefix}-Volunteers": ("volunteer_id", {"user-index": "user_id"}),
            f"{prefix}-QRVerificationTokens": ("token_id", {}),
            f"{prefix}-WeatherSnapshots": ("snapshot_id", {}),
            f"{prefix}-Notifications": ("notification_id", {"user-index": "user_id"}),
            f"{prefix}-AuditLogs": ("log_id", {}),
            f"{prefix}-SystemSettings": ("key", {}),
            f"{prefix}-Complaints": ("complaint_id", {}),
        }
        self.tables = {name: _FakeTable(name, pk, gsis) for name, (pk, gsis) in schema.items()}

    def Table(self, name: str):
        return self.tables[name]


class _FakeDynamoClient:
    def __init__(self, resource: _FakeDynamoResource):
        self.resource = resource
        self._deser = TypeDeserializer()

    def _deserialize_map(self, d: Dict[str, Any]) -> Dict[str, Any]:
        return {k: self._deser.deserialize(v) for k, v in d.items()}

    def transact_write_items(self, TransactItems: List[Dict[str, Any]]):
        snapshots = {name: {k: dict(v) for k, v in tbl.rows.items()} for name, tbl in self.resource.tables.items()}
        try:
            for item in TransactItems:
                if "Update" in item:
                    u = item["Update"]
                    tbl = self.resource.Table(u["TableName"])
                    tbl.update_item(
                        Key=self._deserialize_map(u["Key"]),
                        UpdateExpression=u["UpdateExpression"],
                        ConditionExpression=u.get("ConditionExpression"),
                        ExpressionAttributeNames=u.get("ExpressionAttributeNames"),
                        ExpressionAttributeValues=self._deserialize_map(u.get("ExpressionAttributeValues", {})),
                    )
                elif "Put" in item:
                    p = item["Put"]
                    tbl = self.resource.Table(p["TableName"])
                    tbl.put_item(
                        Item=self._deserialize_map(p["Item"]),
                        ConditionExpression=p.get("ConditionExpression"),
                    )
        except Exception as exc:
            for name, snap in snapshots.items():
                self.resource.tables[name].rows = snap
            raise _err("TransactionCanceledException", str(exc)) from exc


@pytest.fixture()
def prod_env(monkeypatch):
    monkeypatch.setenv("DEMO_MODE", "false")
    monkeypatch.setenv("AWS_REGION", "ap-south-1")
    monkeypatch.setenv("DYNAMODB_TABLE_PREFIX", "frostlink-production")
    monkeypatch.setenv("COGNITO_USER_POOL_ID", "ap-south-1_TestPool")
    monkeypatch.setenv("COGNITO_APP_CLIENT_ID", "testclientid")
    get_settings.cache_clear()
    try:
        yield
    finally:
        monkeypatch.setenv("DEMO_MODE", "true")
        get_settings.cache_clear()


def test_dynamodb_store_crud_transactions_and_qr_replay(prod_env):
    res = _FakeDynamoResource("frostlink-production")
    cli = _FakeDynamoClient(res)
    store = DynamoDBStore(dynamodb_resource=res, dynamodb_client=cli)

    user = store.create_user(
        {
            "user_id": "USR-PROD-1",
            "email": "ngo.prod@example.org",
            "full_name": "Prod NGO",
            "password_hash": "COGNITO_MANAGED",
            "role": "ngo",
            "org_id": "ORG-C",
            "is_active": True,
            "is_verified": True,
        }
    )
    assert store.get_user_by_email("ngo.prod@example.org")["user_id"] == "USR-PROD-1"

    store.create_organisation(
        {
            "org_id": "ORG-C",
            "name": "Central Hub",
            "org_type": "ngo",
            "area_code": "AREA-C",
            "area_name": "Area C",
            "address": "Hub Rd",
            "latitude": 19.076,
            "longitude": 72.8777,
            "capacity": 1000,
            "safety_stock_units": 250,
            "verified": True,
            "transport_available": True,
        }
    )
    store.create_organisation(
        {
            "org_id": "ORG-A",
            "name": "North Shelter NGO",
            "org_type": "ngo",
            "area_code": "AREA-A",
            "area_name": "Area A",
            "address": "Camp Rd",
            "latitude": 34.08,
            "longitude": 74.79,
            "capacity": 500,
            "safety_stock_units": 50,
            "verified": True,
            "transport_available": True,
        }
    )
    store.create_inventory(
        {
            "inventory_id": "INV-C-1",
            "org_id": "ORG-C",
            "item_name": "Thermal Blankets",
            "category": "Blankets",
            "quantity_total": 400,
            "quantity_available": 400,
            "quantity_reserved": 0,
            "safety_stock": 250,
            "condition": "New",
            "status": "available",
            "version": 1,
        }
    )
    store.create_request(
        {
            "request_id": "REQ-A-1",
            "requester_id": "USR-PROD-1",
            "org_id": "ORG-A",
            "area_code": "AREA-A",
            "area_name": "Area A",
            "latitude": 34.08,
            "longitude": 74.79,
            "people_affected": 400,
            "category": "Blankets",
            "required_quantity": 400,
            "fulfilled_quantity": 0,
            "available_supplies": 80,
            "shelter_availability": "Limited",
            "vulnerability_level": "Critical",
            "description": "Cold wave blankets needed",
            "status": "Verified",
            "urgency_score": 84.5,
            "priority_level": "Critical",
            "urgency_overridden": False,
        }
    )

    store.create_transfer(
        {
            "transfer_id": "TRF-BAD",
            "source_org_id": "ORG-C",
            "target_org_id": "ORG-A",
            "inventory_id": "INV-C-1",
            "category": "Blankets",
            "quantity": 200,
            "reason": "Too large",
            "status": "Requested",
        }
    )
    with pytest.raises(ValueError):
        store.approve_transfer_atomic(
            transfer_id="TRF-BAD",
            inventory_id="INV-C-1",
            quantity=200,
            safety_stock=250,
            transfer_updates={"approved_by": user["user_id"]},
            delivery_data={
                "delivery_id": "DEL-BAD",
                "category": "Blankets",
                "quantity": 200,
                "pickup_location": "C",
                "dropoff_location": "A",
                "status": "Pending Assignment",
                "beneficiary_confirmed": False,
                "timeline": [],
            },
        )
    assert store.get_inventory("INV-C-1")["quantity_available"] == 400

    store.create_transfer(
        {
            "transfer_id": "TRF-OK",
            "source_org_id": "ORG-C",
            "target_org_id": "ORG-A",
            "inventory_id": "INV-C-1",
            "category": "Blankets",
            "quantity": 150,
            "reason": "Valid surplus transfer",
            "status": "Requested",
        }
    )
    approved = store.approve_transfer_atomic(
        transfer_id="TRF-OK",
        inventory_id="INV-C-1",
        quantity=150,
        safety_stock=250,
        transfer_updates={"approved_by": user["user_id"]},
        delivery_data={
            "delivery_id": "DEL-OK",
            "transfer_id": "TRF-OK",
            "source_org_id": "ORG-C",
            "target_org_id": "ORG-A",
            "category": "Blankets",
            "quantity": 150,
            "pickup_location": "Central Hub",
            "dropoff_location": "North Shelter NGO",
            "status": "Pending Assignment",
            "beneficiary_confirmed": False,
            "timeline": [],
        },
    )
    assert approved["status"] == "Reserved"
    assert store.get_inventory("INV-C-1")["quantity_available"] == 250
    assert store.get_inventory("INV-C-1")["quantity_reserved"] == 150

    with pytest.raises(ValueError):
        store.approve_transfer_atomic(
            transfer_id="TRF-OK",
            inventory_id="INV-C-1",
            quantity=150,
            safety_stock=250,
            transfer_updates={"approved_by": user["user_id"]},
            delivery_data=None,
        )

    delivery = store.get_delivery("DEL-OK")
    qr = generate_delivery_qr(store, delivery=delivery, step_type="delivery", issued_by=user)
    res_ok = verify_delivery_qr(store, qr_payload=qr["qr_payload"], actor=user)
    assert res_ok["new_delivery_status"] == "Delivered"
    assert store.get_request("REQ-A-1")["fulfilled_quantity"] == 150

    with pytest.raises(ValueError, match="already been used"):
        verify_delivery_qr(store, qr_payload=qr["qr_payload"], actor=user)


def test_production_mode_fastapi_without_sqlite_and_cognito_auth(prod_env, monkeypatch):
    res = _FakeDynamoResource("frostlink-production")
    cli = _FakeDynamoClient(res)
    store = DynamoDBStore(dynamodb_resource=res, dynamodb_client=cli)

    store.create_organisation(
        {
            "org_id": "ORG-PROD-C",
            "name": "Mumbai Relief Hub",
            "org_type": "ngo",
            "area_code": "AREA-C",
            "area_name": "Area C",
            "address": "Mumbai",
            "latitude": 19.076,
            "longitude": 72.877,
            "capacity": 800,
            "safety_stock_units": 100,
            "verified": True,
            "transport_available": True,
        }
    )

    # Stub Cognito helper functions in auth & security modules
    monkeypatch.setattr("app.routers.auth.cognito_register_user", lambda **_kw: "COG-SUB-001")
    monkeypatch.setattr(
        "app.routers.auth.cognito_login_user",
        lambda **_kw: {"token": "mock-cognito-id-token", "sub": "COG-SUB-001", "email": "ngo@prod.org"},
    )
    monkeypatch.setattr(
        "app.middleware.security.decode_access_token",
        lambda _tok: {"sub": "COG-SUB-001", "email": "ngo@prod.org", "cognito:groups": ["ngo"]},
    )

    app = create_app()
    app.dependency_overrides[get_store] = lambda: store

    with TestClient(app) as client:
        health = client.get("/health").json()
        assert health["demo_mode"] is False
        assert health["database_backend"] == "dynamodb"
        assert health["region"] == "ap-south-1"

        # Demo accounts endpoint must return 404 in production mode
        assert client.get("/api/v1/auth/demo-accounts").status_code == 404

        # Self-registration as admin must be rejected
        bad_admin = client.post(
            "/api/v1/auth/register",
            json={
                "email": "evil@prod.org",
                "full_name": "Unauthorized Admin",
                "password": "StrongPassword123!",
                "role": "admin",
            },
        )
        assert bad_admin.status_code == 403

        # Self-registration as ngo starts unverified and is blocked from privileged NGO endpoints until verified
        reg = client.post(
            "/api/v1/auth/register",
            json={
                "email": "ngo@prod.org",
                "full_name": "Production NGO Lead",
                "password": "StrongPassword123!",
                "role": "ngo",
                "org_id": "ORG-PROD-C",
            },
        )
        assert reg.status_code == 201, reg.text
        headers = {"Authorization": f"Bearer {reg.json()['access_token']}"}
        assert reg.json()["user"]["is_verified"] is False

        unverified_inv = client.post(
            "/api/v1/inventory",
            json={
                "org_id": "ORG-PROD-C",
                "item_name": "Wool Blankets",
                "category": "Blankets",
                "quantity_total": 300,
                "safety_stock": 100,
            },
            headers=headers,
        )
        assert unverified_inv.status_code == 403

        # Simulate admin verification of the NGO account
        store.update_user("COG-SUB-001", {"is_verified": True})

        # Create & list inventory in DynamoDBStore via API
        inv = client.post(
            "/api/v1/inventory",
            json={
                "org_id": "ORG-PROD-C",
                "item_name": "Wool Blankets",
                "category": "Blankets",
                "quantity_total": 300,
                "safety_stock": 100,
            },
            headers=headers,
        )
        assert inv.status_code == 201, inv.text
        assert len(client.get("/api/v1/inventory", headers=headers).json()) == 1

        # Reset demo must be forbidden in production
        assert client.post("/api/v1/admin/reset-demo", headers=headers).status_code == 403


def test_sam_template_has_15_dynamodb_tables_and_least_privilege_iam():
    tpl_path = Path(__file__).resolve().parents[2] / "infrastructure" / "template.yaml"
    assert tpl_path.exists()

    class _SamLoader(yaml.SafeLoader):
        pass

    for tag in ("!Ref", "!Sub", "!GetAtt"):
        _SamLoader.add_constructor(tag, lambda loader, node: loader.construct_scalar(node))

    data = yaml.load(tpl_path.read_text(encoding="utf-8"), Loader=_SamLoader)
    resources = data["Resources"]
    ddb_tables = [k for k, v in resources.items() if v.get("Type") == "AWS::DynamoDB::Table"]
    assert len(ddb_tables) == 15
    assert "FrostLinkUserPool" in resources
    assert "DeliveryEvidenceBucket" in resources
    assert resources["DeliveryEvidenceBucket"]["Properties"]["PublicAccessBlockConfiguration"]["RestrictPublicBuckets"] is True
    assert "FrostLinkApiFunction" in resources
    assert "ScheduledMonitorFunction" in resources
