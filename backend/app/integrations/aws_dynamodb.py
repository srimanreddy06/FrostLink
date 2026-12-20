"""Amazon DynamoDB conditional-write & transaction helpers for DEMO_MODE=false."""

import boto3
from botocore.exceptions import ClientError

from app.config.settings import get_settings


def reserve_dynamodb_inventory_atomic(inventory_id: str, quantity: int) -> None:
    """Atomically reserve inventory in DynamoDB using ConditionExpression to prevent negative stock."""
    settings = get_settings()
    if settings.demo_mode:
        raise RuntimeError("reserve_dynamodb_inventory_atomic is intended for AWS mode (DEMO_MODE=false).")

    client = boto3.client("dynamodb", region_name=settings.aws_region)
    table_name = f"{settings.dynamodb_table_prefix}-Inventory"
    try:
        client.update_item(
            TableName=table_name,
            Key={"inventory_id": {"S": inventory_id}},
            UpdateExpression=(
                "SET quantity_available = quantity_available - :qty, "
                "quantity_reserved = quantity_reserved + :qty, "
                "version = version + :one"
            ),
            ConditionExpression="attribute_exists(inventory_id) AND quantity_available >= :qty AND #st = :avail",
            ExpressionAttributeNames={"#st": "status"},
            ExpressionAttributeValues={
                ":qty": {"N": str(quantity)},
                ":one": {"N": "1"},
                ":avail": {"S": "available"},
            },
        )
    except ClientError as exc:
        if exc.response["Error"]["Code"] == "ConditionalCheckFailedException":
            raise ValueError(f"Insufficient or unavailable DynamoDB stock for {inventory_id}.") from exc
        raise
