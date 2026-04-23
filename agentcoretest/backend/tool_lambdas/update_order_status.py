"""update_order_status Lambda — Update order status field.

Requirement 4.3: E-Commerce Agent tool — update_order_status
"""

import json
import logging
import os
import time

import boto3

logger = logging.getLogger(__name__)
logger.setLevel(logging.INFO)

ORDERS_TABLE_NAME = os.environ.get("ORDERS_TABLE_NAME", "agentcore-demo-orders")
dynamodb = boto3.resource("dynamodb")
table = dynamodb.Table(ORDERS_TABLE_NAME)

VALID_STATUSES = {"pending", "paid", "shipped", "delivered", "cancelled"}


def handler(event, context):
    """Lambda entry point for update_order_status tool."""
    try:
        if "body" in event:
            body = json.loads(event.get("body", "{}")) if isinstance(event.get("body"), str) else event.get("body", {})
        else:
            body = event
        order_id = body.get("order_id", "")
        new_status = body.get("status", "")

        if not order_id:
            return _response(400, {"error": "order_id is required"})
        if new_status not in VALID_STATUSES:
            return _response(400, {"error": f"Invalid status. Must be one of: {', '.join(sorted(VALID_STATUSES))}"})

        now = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        response = table.update_item(
            Key={"order_id": order_id},
            UpdateExpression="SET #s = :status, updated_at = :now",
            ConditionExpression="attribute_exists(order_id)",
            ExpressionAttributeNames={"#s": "status"},
            ExpressionAttributeValues={":status": new_status, ":now": now},
            ReturnValues="ALL_NEW",
        )

        updated = response.get("Attributes", {})
        return _response(200, {
            "order_id": order_id,
            "status": new_status,
            "updated_at": now,
        })

    except dynamodb.meta.client.exceptions.ConditionalCheckFailedException:
        return _response(404, {"error": f"Order {order_id} not found"})
    except Exception as e:
        logger.error("update_order_status error: %s", e)
        return _response(500, {"error": str(e)})


def _response(status_code: int, body: dict) -> dict:
    return {
        "statusCode": status_code,
        "headers": {
            "Content-Type": "application/json",
            "Access-Control-Allow-Origin": "*",
        },
        "body": json.dumps(body, ensure_ascii=False, default=str),
    }
