"""Amazon DynamoDB persistence implementation for AWS production mode (DEMO_MODE=false)."""

from datetime import datetime, timezone
from decimal import Decimal
from typing import Any, Dict, List, Optional
import boto3
from boto3.dynamodb.conditions import Key
from boto3.dynamodb.types import TypeSerializer
from botocore.exceptions import ClientError

from app.config.settings import get_settings
from app.repositories.base import FrostLinkStore


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _to_dynamo(value: Any) -> Any:
    """Convert Python floats/datetimes recursively for boto3 DynamoDB resource."""
    if isinstance(value, float):
        return Decimal(str(value))
    if isinstance(value, datetime):
        return value.isoformat()
    if isinstance(value, dict):
        return {k: _to_dynamo(v) for k, v in value.items() if v is not None}
    if isinstance(value, list):
        return [_to_dynamo(v) for v in value]
    return value


def _from_dynamo(value: Any) -> Any:
    """Convert DynamoDB Decimals back to int/float cleanly."""
    if isinstance(value, Decimal):
        return int(value) if value % 1 == 0 else float(value)
    if isinstance(value, dict):
        return {k: _from_dynamo(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_from_dynamo(v) for v in value]
    return value


class DynamoDBStore(FrostLinkStore):
    """Production DynamoDB repository with conditional writes and transactions."""

    def __init__(self, dynamodb_resource=None, dynamodb_client=None):
        settings = get_settings()
        self.prefix = settings.dynamodb_table_prefix
        self.resource = dynamodb_resource or boto3.resource("dynamodb", region_name=settings.aws_region)
        self.client = dynamodb_client or boto3.client("dynamodb", region_name=settings.aws_region)
        self._serializer = TypeSerializer()

    def _table_name(self, suffix: str) -> str:
        return f"{self.prefix}-{suffix}"

    def _table(self, suffix: str):
        return self.resource.Table(self._table_name(suffix))

    def _serialize_attr_values(self, mapping: Dict[str, Any]) -> Dict[str, Any]:
        return {k: self._serializer.serialize(_to_dynamo(v)) for k, v in mapping.items()}

    def _get_item(self, suffix: str, key: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        resp = self._table(suffix).get_item(Key=key)
        item = resp.get("Item")
        return _from_dynamo(item) if item else None

    def _scan_all(self, suffix: str) -> List[Dict[str, Any]]:
        table = self._table(suffix)
        items: List[Dict[str, Any]] = []
        resp = table.scan()
        items.extend(resp.get("Items", []))
        while "LastEvaluatedKey" in resp:
            resp = table.scan(ExclusiveStartKey=resp["LastEvaluatedKey"])
            items.extend(resp.get("Items", []))
        return [_from_dynamo(i) for i in items]

    def _put_item(self, suffix: str, data: Dict[str, Any], condition: Optional[str] = None) -> Dict[str, Any]:
        clean = _to_dynamo(data)
        kwargs: Dict[str, Any] = {"Item": clean}
        if condition:
            kwargs["ConditionExpression"] = condition
        self._table(suffix).put_item(**kwargs)
        return _from_dynamo(clean)

    def _update_fields(self, suffix: str, key: Dict[str, Any], updates: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        if not updates:
            return self._get_item(suffix, key)
        expr_parts = []
        attr_names = {}
        attr_vals = {}
        for idx, (k, v) in enumerate(updates.items()):
            name_ph = f"#f{idx}"
            val_ph = f":v{idx}"
            attr_names[name_ph] = k
            if v is None:
                continue
            attr_vals[val_ph] = _to_dynamo(v)
            expr_parts.append(f"{name_ph} = {val_ph}")

        if not expr_parts:
            return self._get_item(suffix, key)

        try:
            resp = self._table(suffix).update_item(
                Key=key,
                UpdateExpression="SET " + ", ".join(expr_parts),
                ConditionExpression=" AND ".join(f"attribute_exists({k})" for k in key),
                ExpressionAttributeNames=attr_names,
                ExpressionAttributeValues=attr_vals,
                ReturnValues="ALL_NEW",
            )
            return _from_dynamo(resp.get("Attributes"))
        except ClientError as exc:
            if exc.response["Error"]["Code"] == "ConditionalCheckFailedException":
                return None
            raise

    # --- Users ---
    def get_user_by_id(self, user_id: str) -> Optional[Dict[str, Any]]:
        return self._get_item("Users", {"user_id": user_id})

    def get_user_by_email(self, email: str) -> Optional[Dict[str, Any]]:
        resp = self._table("Users").query(
            IndexName="email-index",
            KeyConditionExpression=Key("email").eq(email.lower()),
            Limit=1,
        )
        items = resp.get("Items", [])
        return _from_dynamo(items[0]) if items else None

    def list_users(self) -> List[Dict[str, Any]]:
        items = self._scan_all("Users")
        items.sort(key=lambda x: x.get("created_at", ""), reverse=True)
        return items

    def create_user(self, data: Dict[str, Any]) -> Dict[str, Any]:
        payload = {**data, "email": data["email"].lower(), "created_at": data.get("created_at") or _now_iso()}
        return self._put_item("Users", payload, condition="attribute_not_exists(user_id)")

    def update_user(self, user_id: str, updates: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        return self._update_fields("Users", {"user_id": user_id}, updates)

    def count_users(self) -> int:
        return len(self._scan_all("Users"))

    # --- Organisations ---
    def get_organisation(self, org_id: str) -> Optional[Dict[str, Any]]:
        return self._get_item("Organisations", {"org_id": org_id})

    def list_organisations(
        self,
        *,
        org_type: Optional[str] = None,
        area_code: Optional[str] = None,
        verified: Optional[bool] = None,
    ) -> List[Dict[str, Any]]:
        if area_code:
            resp = self._table("Organisations").query(
                IndexName="area-index",
                KeyConditionExpression=Key("area_code").eq(area_code),
            )
            items = [_from_dynamo(i) for i in resp.get("Items", [])]
        else:
            items = self._scan_all("Organisations")

        if org_type is not None:
            items = [i for i in items if i.get("org_type") == org_type]
        if verified is not None:
            items = [i for i in items if i.get("verified") is verified]
        items.sort(key=lambda x: x.get("area_code", ""))
        return items

    def create_organisation(self, data: Dict[str, Any]) -> Dict[str, Any]:
        payload = {**data, "created_at": data.get("created_at") or _now_iso()}
        return self._put_item("Organisations", payload)

    def update_organisation(self, org_id: str, updates: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        return self._update_fields("Organisations", {"org_id": org_id}, updates)

    # --- Donations ---
    def get_donation(self, donation_id: str) -> Optional[Dict[str, Any]]:
        return self._get_item("Donations", {"donation_id": donation_id})

    def list_donations(
        self,
        *,
        donor_id: Optional[str] = None,
        target_org_id: Optional[str] = None,
        status: Optional[str] = None,
        category: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        if donor_id:
            resp = self._table("Donations").query(
                IndexName="donor-index",
                KeyConditionExpression=Key("donor_id").eq(donor_id),
            )
            items = [_from_dynamo(i) for i in resp.get("Items", [])]
        else:
            items = self._scan_all("Donations")

        if target_org_id:
            items = [i for i in items if i.get("target_org_id") in (target_org_id, None)]
        if status:
            items = [i for i in items if i.get("status") == status]
        if category:
            items = [i for i in items if i.get("category") == category]
        items.sort(key=lambda x: x.get("created_at", ""), reverse=True)
        return items

    def create_donation(self, data: Dict[str, Any]) -> Dict[str, Any]:
        now = _now_iso()
        payload = {**data, "created_at": data.get("created_at") or now, "updated_at": data.get("updated_at") or now}
        return self._put_item("Donations", payload)

    def update_donation(self, donation_id: str, updates: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        return self._update_fields("Donations", {"donation_id": donation_id}, {**updates, "updated_at": _now_iso()})

    # --- Inventory ---
    def get_inventory(self, inventory_id: str) -> Optional[Dict[str, Any]]:
        return self._get_item("Inventory", {"inventory_id": inventory_id})

    def get_inventory_by_source_donation(self, donation_id: str) -> Optional[Dict[str, Any]]:
        items = self._scan_all("Inventory")
        for item in items:
            if item.get("source_donation_id") == donation_id:
                return item
        return None

    def list_inventory(
        self,
        *,
        org_id: Optional[str] = None,
        category: Optional[str] = None,
        status: Optional[str] = None,
        has_expiry: bool = False,
    ) -> List[Dict[str, Any]]:
        if org_id:
            kce = Key("org_id").eq(org_id)
            if category:
                kce = kce & Key("category").eq(category)
            resp = self._table("Inventory").query(IndexName="org-category-index", KeyConditionExpression=kce)
            items = [_from_dynamo(i) for i in resp.get("Items", [])]
        else:
            items = self._scan_all("Inventory")
            if category:
                items = [i for i in items if i.get("category") == category]

        if status:
            items = [i for i in items if i.get("status") == status]
        if has_expiry:
            items = [i for i in items if i.get("expiry_date")]
        items.sort(key=lambda x: x.get("updated_at", ""), reverse=True)
        return items

    def create_inventory(self, data: Dict[str, Any]) -> Dict[str, Any]:
        now = _now_iso()
        payload = {
            **data,
            "quantity_reserved": data.get("quantity_reserved", 0),
            "version": data.get("version", 1),
            "created_at": data.get("created_at") or now,
            "updated_at": data.get("updated_at") or now,
        }
        return self._put_item("Inventory", payload)

    def update_inventory(self, inventory_id: str, updates: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        return self._update_fields("Inventory", {"inventory_id": inventory_id}, {**updates, "updated_at": _now_iso()})

    def reserve_inventory_atomic(self, inventory_id: str, quantity: int) -> Dict[str, Any]:
        if quantity <= 0:
            raise ValueError("Reservation quantity must be positive.")
        inv = self.get_inventory(inventory_id)
        if not inv:
            raise ValueError(f"Inventory item {inventory_id} not found.")
        if inv.get("status") != "available":
            raise ValueError(f"Inventory item {inventory_id} is '{inv.get('status')}' and cannot be allocated.")
        expected_version = int(inv.get("version", 1))
        try:
            resp = self._table("Inventory").update_item(
                Key={"inventory_id": inventory_id},
                UpdateExpression=(
                    "SET quantity_available = quantity_available - :qty, "
                    "quantity_reserved = quantity_reserved + :qty, "
                    "version = version + :one, "
                    "updated_at = :now"
                ),
                ConditionExpression=(
                    "attribute_exists(inventory_id) AND #st = :avail AND "
                    "quantity_available >= :qty AND version = :ver"
                ),
                ExpressionAttributeNames={"#st": "status"},
                ExpressionAttributeValues={
                    ":qty": Decimal(str(quantity)),
                    ":one": Decimal("1"),
                    ":avail": "available",
                    ":ver": Decimal(str(expected_version)),
                    ":now": _now_iso(),
                },
                ReturnValues="ALL_NEW",
            )
            return _from_dynamo(resp["Attributes"])
        except ClientError as exc:
            if exc.response["Error"]["Code"] == "ConditionalCheckFailedException":
                raise ValueError(
                    f"Insufficient stock or concurrent update blocked for inventory {inventory_id}."
                ) from exc
            raise

    def consume_reserved_inventory_atomic(self, inventory_id: str, quantity: int) -> Optional[Dict[str, Any]]:
        if quantity <= 0:
            return self.get_inventory(inventory_id)
        try:
            resp = self._table("Inventory").update_item(
                Key={"inventory_id": inventory_id},
                UpdateExpression=(
                    "SET quantity_reserved = quantity_reserved - :qty, "
                    "quantity_total = quantity_total - :qty, "
                    "version = version + :one, updated_at = :now"
                ),
                ConditionExpression="attribute_exists(inventory_id) AND quantity_reserved >= :qty AND quantity_total >= :qty",
                ExpressionAttributeValues={
                    ":qty": Decimal(str(quantity)),
                    ":one": Decimal("1"),
                    ":now": _now_iso(),
                },
                ReturnValues="ALL_NEW",
            )
            return _from_dynamo(resp["Attributes"])
        except ClientError as exc:
            if exc.response["Error"]["Code"] == "ConditionalCheckFailedException":
                return None
            raise

    def credit_inventory_atomic(self, inventory_id: str, quantity: int) -> Optional[Dict[str, Any]]:
        resp = self._table("Inventory").update_item(
            Key={"inventory_id": inventory_id},
            UpdateExpression=(
                "SET quantity_available = quantity_available + :qty, "
                "quantity_total = quantity_total + :qty, "
                "version = version + :one, updated_at = :now"
            ),
            ConditionExpression="attribute_exists(inventory_id)",
            ExpressionAttributeValues={
                ":qty": Decimal(str(quantity)),
                ":one": Decimal("1"),
                ":now": _now_iso(),
            },
            ReturnValues="ALL_NEW",
        )
        return _from_dynamo(resp.get("Attributes"))

    # --- Relief Requests ---
    def get_request(self, request_id: str) -> Optional[Dict[str, Any]]:
        return self._get_item("ReliefRequests", {"request_id": request_id})

    def list_requests(
        self,
        *,
        requester_id: Optional[str] = None,
        org_id: Optional[str] = None,
        status_in: Optional[List[str]] = None,
        status_neq: Optional[str] = None,
        area_code: Optional[str] = None,
        category: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        if status_in and len(status_in) == 1:
            resp = self._table("ReliefRequests").query(
                IndexName="status-urgency-index",
                KeyConditionExpression=Key("status").eq(status_in[0]),
                ScanIndexForward=False,
            )
            items = [_from_dynamo(i) for i in resp.get("Items", [])]
        else:
            items = self._scan_all("ReliefRequests")

        if requester_id:
            items = [i for i in items if i.get("requester_id") == requester_id]
        if org_id:
            items = [i for i in items if i.get("org_id") == org_id]
        if status_in:
            items = [i for i in items if i.get("status") in status_in]
        if status_neq:
            items = [i for i in items if i.get("status") != status_neq]
        if area_code:
            items = [i for i in items if i.get("area_code") == area_code]
        if category:
            items = [i for i in items if i.get("category") == category]

        items.sort(key=lambda x: float(x.get("urgency_score", 0.0)), reverse=True)
        return items

    def create_request(self, data: Dict[str, Any]) -> Dict[str, Any]:
        now = _now_iso()
        payload = {**data, "submitted_at": data.get("submitted_at") or now, "updated_at": data.get("updated_at") or now}
        return self._put_item("ReliefRequests", payload)

    def update_request(self, request_id: str, updates: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        return self._update_fields("ReliefRequests", {"request_id": request_id}, {**updates, "updated_at": _now_iso()})

    # --- Allocations ---
    def get_allocation(self, allocation_id: str) -> Optional[Dict[str, Any]]:
        return self._get_item("Allocations", {"allocation_id": allocation_id})

    def find_recommended_allocation(self, request_id: str, inventory_id: str) -> Optional[Dict[str, Any]]:
        resp = self._table("Allocations").query(
            IndexName="request-index",
            KeyConditionExpression=Key("request_id").eq(request_id),
        )
        for item in resp.get("Items", []):
            if item.get("inventory_id") == inventory_id and item.get("status") == "Recommended":
                return _from_dynamo(item)
        return None

    def list_allocations(self, *, status: Optional[str] = None) -> List[Dict[str, Any]]:
        items = self._scan_all("Allocations")
        if status:
            items = [i for i in items if i.get("status") == status]
        items.sort(key=lambda x: (float(x.get("matching_score", 0.0)), x.get("created_at", "")), reverse=True)
        return items

    def create_allocation(self, data: Dict[str, Any]) -> Dict[str, Any]:
        now = _now_iso()
        payload = {**data, "created_at": data.get("created_at") or now, "updated_at": data.get("updated_at") or now}
        return self._put_item("Allocations", payload)

    def update_allocation(self, allocation_id: str, updates: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        return self._update_fields("Allocations", {"allocation_id": allocation_id}, {**updates, "updated_at": _now_iso()})

    def approve_allocation_atomic(
        self,
        *,
        allocation_id: str,
        inventory_id: str,
        quantity: int,
        allocation_updates: Dict[str, Any],
        delivery_data: Dict[str, Any],
    ) -> Dict[str, Any]:
        now = _now_iso()
        inv = self.get_inventory(inventory_id)
        if not inv:
            raise ValueError(f"Inventory item {inventory_id} not found.")
        expected_version = int(inv.get("version", 1))
        del_payload = {**delivery_data, "created_at": delivery_data.get("created_at") or now, "updated_at": now}

        transact_items = [
            {
                "Update": {
                    "TableName": self._table_name("Inventory"),
                    "Key": self._serialize_attr_values({"inventory_id": inventory_id}),
                    "UpdateExpression": (
                        "SET quantity_available = quantity_available - :qty, "
                        "quantity_reserved = quantity_reserved + :qty, "
                        "version = version + :one, updated_at = :now"
                    ),
                    "ConditionExpression": (
                        "attribute_exists(inventory_id) AND #st = :avail AND "
                        "quantity_available >= :qty AND version = :ver"
                    ),
                    "ExpressionAttributeNames": {"#st": "status"},
                    "ExpressionAttributeValues": self._serialize_attr_values(
                        {"qty": quantity, "one": 1, "avail": "available", "ver": expected_version, "now": now}
                    )
                    if False
                    else self._serialize_attr_values(
                        {":qty": quantity, ":one": 1, ":avail": "available", ":ver": expected_version, ":now": now}
                    ),
                }
            },
            {
                "Update": {
                    "TableName": self._table_name("Allocations"),
                    "Key": self._serialize_attr_values({"allocation_id": allocation_id}),
                    "UpdateExpression": (
                        "SET approved_quantity = :aqty, #st = :approved, approved_by = :aby, "
                        "unmet_demand_after = :unmet, updated_at = :now"
                    ),
                    "ConditionExpression": "attribute_exists(allocation_id) AND #st = :rec",
                    "ExpressionAttributeNames": {"#st": "status"},
                    "ExpressionAttributeValues": self._serialize_attr_values(
                        {
                            ":aqty": allocation_updates["approved_quantity"],
                            ":approved": "Approved",
                            ":aby": allocation_updates["approved_by"],
                            ":unmet": allocation_updates.get("unmet_demand_after", 0),
                            ":rec": "Recommended",
                            ":now": now,
                        }
                    ),
                }
            },
            {
                "Put": {
                    "TableName": self._table_name("Deliveries"),
                    "Item": self._serialize_attr_values(del_payload),
                    "ConditionExpression": "attribute_not_exists(delivery_id)",
                }
            },
        ]
        try:
            self.client.transact_write_items(TransactItems=transact_items)
        except ClientError as exc:
            if exc.response["Error"]["Code"] in ("TransactionCanceledException", "ConditionalCheckFailedException"):
                raise ValueError(
                    "Atomic allocation approval failed: allocation already processed or insufficient stock."
                ) from exc
            raise
        return self.get_allocation(allocation_id) or {}

    # --- Resource Transfers ---
    def get_transfer(self, transfer_id: str) -> Optional[Dict[str, Any]]:
        return self._get_item("ResourceTransfers", {"transfer_id": transfer_id})

    def list_transfers(self, *, status: Optional[str] = None) -> List[Dict[str, Any]]:
        items = self._scan_all("ResourceTransfers")
        if status:
            items = [i for i in items if i.get("status") == status]
        items.sort(key=lambda x: x.get("created_at", ""), reverse=True)
        return items

    def create_transfer(self, data: Dict[str, Any]) -> Dict[str, Any]:
        now = _now_iso()
        payload = {**data, "created_at": data.get("created_at") or now, "updated_at": data.get("updated_at") or now}
        return self._put_item("ResourceTransfers", payload)

    def update_transfer(self, transfer_id: str, updates: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        return self._update_fields("ResourceTransfers", {"transfer_id": transfer_id}, {**updates, "updated_at": _now_iso()})

    def approve_transfer_atomic(
        self,
        *,
        transfer_id: str,
        inventory_id: str,
        quantity: int,
        safety_stock: int,
        transfer_updates: Dict[str, Any],
        delivery_data: Optional[Dict[str, Any]],
    ) -> Dict[str, Any]:
        now = _now_iso()
        inv = self.get_inventory(inventory_id)
        if not inv:
            raise ValueError(f"Inventory item {inventory_id} not found.")
        expected_version = int(inv.get("version", 1))
        min_required_available = quantity + safety_stock

        transact_items = [
            {
                "Update": {
                    "TableName": self._table_name("Inventory"),
                    "Key": self._serialize_attr_values({"inventory_id": inventory_id}),
                    "UpdateExpression": (
                        "SET quantity_available = quantity_available - :qty, "
                        "quantity_reserved = quantity_reserved + :qty, "
                        "version = version + :one, updated_at = :now"
                    ),
                    "ConditionExpression": (
                        "attribute_exists(inventory_id) AND #st = :avail AND "
                        "quantity_available >= :min_avail AND version = :ver"
                    ),
                    "ExpressionAttributeNames": {"#st": "status"},
                    "ExpressionAttributeValues": self._serialize_attr_values(
                        {
                            ":qty": quantity,
                            ":one": 1,
                            ":avail": "available",
                            ":min_avail": min_required_available,
                            ":ver": expected_version,
                            ":now": now,
                        }
                    ),
                }
            },
            {
                "Update": {
                    "TableName": self._table_name("ResourceTransfers"),
                    "Key": self._serialize_attr_values({"transfer_id": transfer_id}),
                    "UpdateExpression": "SET #st = :reserved, approved_by = :aby, updated_at = :now",
                    "ConditionExpression": "attribute_exists(transfer_id) AND (#st = :rec OR #st = :req)",
                    "ExpressionAttributeNames": {"#st": "status"},
                    "ExpressionAttributeValues": self._serialize_attr_values(
                        {
                            ":reserved": "Reserved",
                            ":aby": transfer_updates["approved_by"],
                            ":rec": "Recommended",
                            ":req": "Requested",
                            ":now": now,
                        }
                    ),
                }
            },
        ]
        if delivery_data:
            del_payload = {**delivery_data, "created_at": delivery_data.get("created_at") or now, "updated_at": now}
            transact_items.append(
                {
                    "Put": {
                        "TableName": self._table_name("Deliveries"),
                        "Item": self._serialize_attr_values(del_payload),
                        "ConditionExpression": "attribute_not_exists(delivery_id)",
                    }
                }
            )

        try:
            self.client.transact_write_items(TransactItems=transact_items)
        except ClientError as exc:
            if exc.response["Error"]["Code"] in ("TransactionCanceledException", "ConditionalCheckFailedException"):
                raise ValueError(
                    f"Transfer approval blocked: violates safety stock ({safety_stock}) or already processed."
                ) from exc
            raise
        return self.get_transfer(transfer_id) or {}

    # --- Deliveries ---
    def get_delivery(self, delivery_id: str) -> Optional[Dict[str, Any]]:
        return self._get_item("Deliveries", {"delivery_id": delivery_id})

    def get_delivery_by_transfer(self, transfer_id: str) -> Optional[Dict[str, Any]]:
        resp = self._table("Deliveries").query(
            IndexName="transfer-index",
            KeyConditionExpression=Key("transfer_id").eq(transfer_id),
            Limit=1,
        )
        items = resp.get("Items", [])
        return _from_dynamo(items[0]) if items else None

    def list_deliveries(self, *, status: Optional[str] = None) -> List[Dict[str, Any]]:
        items = self._scan_all("Deliveries")
        if status:
            items = [i for i in items if i.get("status") == status]
        items.sort(key=lambda x: x.get("created_at", ""), reverse=True)
        return items

    def create_delivery(self, data: Dict[str, Any]) -> Dict[str, Any]:
        now = _now_iso()
        payload = {**data, "created_at": data.get("created_at") or now, "updated_at": data.get("updated_at") or now}
        return self._put_item("Deliveries", payload)

    def update_delivery(self, delivery_id: str, updates: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        return self._update_fields("Deliveries", {"delivery_id": delivery_id}, {**updates, "updated_at": _now_iso()})

    # --- Volunteers ---
    def get_volunteer(self, volunteer_id: str) -> Optional[Dict[str, Any]]:
        return self._get_item("Volunteers", {"volunteer_id": volunteer_id})

    def get_volunteer_by_user(self, user_id: str) -> Optional[Dict[str, Any]]:
        resp = self._table("Volunteers").query(
            IndexName="user-index",
            KeyConditionExpression=Key("user_id").eq(user_id),
            Limit=1,
        )
        items = resp.get("Items", [])
        return _from_dynamo(items[0]) if items else None

    def list_volunteers(self) -> List[Dict[str, Any]]:
        return self._scan_all("Volunteers")

    def create_volunteer(self, data: Dict[str, Any]) -> Dict[str, Any]:
        payload = {**data, "created_at": data.get("created_at") or _now_iso()}
        return self._put_item("Volunteers", payload)

    def update_volunteer(self, volunteer_id: str, updates: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        return self._update_fields("Volunteers", {"volunteer_id": volunteer_id}, updates)

    # --- QR Tokens ---
    def get_qr_token(self, token_id: str) -> Optional[Dict[str, Any]]:
        return self._get_item("QRVerificationTokens", {"token_id": token_id})

    def create_qr_token(self, data: Dict[str, Any]) -> Dict[str, Any]:
        payload = {**data, "created_at": data.get("created_at") or _now_iso()}
        return self._put_item("QRVerificationTokens", payload)

    def consume_qr_token_atomic(self, token_id: str, used_at: str, used_by: str) -> Dict[str, Any]:
        try:
            resp = self._table("QRVerificationTokens").update_item(
                Key={"token_id": token_id},
                UpdateExpression="SET is_used = :true, used_at = :used_at, used_by = :used_by",
                ConditionExpression="attribute_exists(token_id) AND is_used = :false",
                ExpressionAttributeValues={
                    ":true": True,
                    ":false": False,
                    ":used_at": used_at,
                    ":used_by": used_by,
                },
                ReturnValues="ALL_NEW",
            )
            return _from_dynamo(resp["Attributes"])
        except ClientError as exc:
            if exc.response["Error"]["Code"] == "ConditionalCheckFailedException":
                raise ValueError("Duplicate confirmation blocked: this QR token has already been used.") from exc
            raise

    # --- Weather Snapshots ---
    def upsert_weather_snapshot(self, snapshot_id: str, data: Dict[str, Any]) -> Dict[str, Any]:
        payload = {**data, "snapshot_id": snapshot_id}
        return self._put_item("WeatherSnapshots", payload)

    def list_weather_snapshots(self) -> List[Dict[str, Any]]:
        return self._scan_all("WeatherSnapshots")

    # --- Notifications ---
    def get_notification(self, notification_id: str) -> Optional[Dict[str, Any]]:
        return self._get_item("Notifications", {"notification_id": notification_id})

    def list_notifications(self, *, user_id: str, role: str, limit: int = 50) -> List[Dict[str, Any]]:
        items = self._scan_all("Notifications")
        filtered = [
            n
            for n in items
            if n.get("user_id") == user_id
            or n.get("role_target") == role
            or (n.get("user_id") is None and n.get("role_target") is None)
        ]
        filtered.sort(key=lambda x: x.get("created_at", ""), reverse=True)
        return filtered[:limit]

    def create_notification(self, data: Dict[str, Any]) -> Dict[str, Any]:
        payload = {**data, "is_read": data.get("is_read", False), "created_at": data.get("created_at") or _now_iso()}
        return self._put_item("Notifications", payload)

    def mark_notification_read(self, notification_id: str) -> Optional[Dict[str, Any]]:
        return self._update_fields("Notifications", {"notification_id": notification_id}, {"is_read": True})

    # --- Audit Logs ---
    def create_audit_log(self, data: Dict[str, Any]) -> Dict[str, Any]:
        payload = {**data, "created_at": data.get("created_at") or _now_iso()}
        return self._put_item("AuditLogs", payload)

    def list_audit_logs(self, limit: int = 80) -> List[Dict[str, Any]]:
        items = self._scan_all("AuditLogs")
        items.sort(key=lambda x: x.get("created_at", ""), reverse=True)
        return items[: min(200, limit)]

    # --- System Settings ---
    def get_setting(self, key: str) -> Optional[Dict[str, Any]]:
        return self._get_item("SystemSettings", {"key": key})

    def set_setting(self, key: str, value: Dict[str, Any], updated_by: Optional[str] = None) -> Dict[str, Any]:
        payload = {"key": key, "value": value, "updated_by": updated_by, "updated_at": _now_iso()}
        return self._put_item("SystemSettings", payload)

    # --- Complaints ---
    def get_complaint(self, complaint_id: str) -> Optional[Dict[str, Any]]:
        return self._get_item("Complaints", {"complaint_id": complaint_id})

    def list_complaints(self, *, reporter_id: Optional[str] = None) -> List[Dict[str, Any]]:
        items = self._scan_all("Complaints")
        if reporter_id:
            items = [i for i in items if i.get("reporter_id") == reporter_id]
        items.sort(key=lambda x: x.get("created_at", ""), reverse=True)
        return items

    def create_complaint(self, data: Dict[str, Any]) -> Dict[str, Any]:
        payload = {**data, "created_at": data.get("created_at") or _now_iso()}
        return self._put_item("Complaints", payload)

    def update_complaint(self, complaint_id: str, updates: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        return self._update_fields("Complaints", {"complaint_id": complaint_id}, updates)
