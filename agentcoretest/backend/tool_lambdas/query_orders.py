"""query_orders Lambda — Query orders by order_id or user_name.

Supports lookup by order_id (direct get) or user_name (GSI query).

Requirement 4.3: E-Commerce Agent tool — query_orders
"""

import json
import logging
import os

import boto3
from boto3.dynamodb.conditions import Key

logger = logging.getLogger(__name__)
logger.setLevel(logging.INFO)

ORDERS_TABLE_NAME = os.environ.get("ORDERS_TABLE_NAME", "agentcore-demo-orders")
dynamodb = boto3.resource("dynamodb")
table = dynamodb.Table(ORDERS_TABLE_NAME)


def handler(event, context):
    """Lambda entry point for query_orders tool."""
    try:
        if "body" in event:
            body = json.loads(event.get("body", "{}")) if isinstance(event.get("body"), str) else event.get("body", {})
        else:
            body = event
        order_id = body.get("order_id", "")
        user_name = body.get("user_name", "")

        if order_id:
            # Direct get by primary key
            response = table.get_item(Key={"order_id": order_id})
            item = response.get("Item")
            if not item:
                return _response(404, {"error": f"Order {order_id} not found"})
            return _response(200, {"orders": [_format_order(item)], "count": 1})

        if user_name:
            # Query using GSI user_name-index
            response = table.query(
                IndexName="user_name-index",
                KeyConditionExpression=Key("user_name").eq(user_name),
                ScanIndexForward=False,  # newest first
            )
            orders = [_format_order(item) for item in response.get("Items", [])]
            return _response(200, {"orders": orders, "count": len(orders)})

        return _response(400, {"error": "order_id or user_name is required"})

    except Exception as e:
        logger.error("query_orders error: %s", e)
        return _response(500, {"error": str(e)})


def _format_order(item: dict) -> dict:
    """Format a DynamoDB order item for API response."""
    return {
        "order_id": item["order_id"],
        "user_name": item.get("user_name", ""),
        "items": item.get("items", []),
        "total_amount": float(item.get("total_amount", 0)),
        "status": item.get("status", ""),
        "created_at": item.get("created_at", ""),
        "updated_at": item.get("updated_at", ""),
    }


def _response(status_code: int, body: dict) -> dict:
    return {
        "statusCode": status_code,
        "headers": {
            "Content-Type": "application/json",
            "Access-Control-Allow-Origin": "*",
        },
        "body": json.dumps(body, ensure_ascii=False, default=str),
    }
