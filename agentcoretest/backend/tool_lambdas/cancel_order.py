"""cancel_order Lambda — Cancel order and restore stock transactionally.

Uses DynamoDB transactions to atomically restore stock and update
order status to 'cancelled'.

Requirements:
  4.3: E-Commerce Agent tool — cancel_order
  4.9: Restore stock on order cancellation
"""

import json
import logging
import os
import time

import boto3

logger = logging.getLogger(__name__)
logger.setLevel(logging.INFO)

PRODUCTS_TABLE_NAME = os.environ.get("PRODUCTS_TABLE_NAME", "agentcore-demo-products")
ORDERS_TABLE_NAME = os.environ.get("ORDERS_TABLE_NAME", "agentcore-demo-orders")
dynamodb_client = boto3.client("dynamodb")
dynamodb_resource = boto3.resource("dynamodb")
orders_table = dynamodb_resource.Table(ORDERS_TABLE_NAME)


def handler(event, context):
    """Lambda entry point for cancel_order tool."""
    try:
        if "body" in event:
            body = json.loads(event.get("body", "{}")) if isinstance(event.get("body"), str) else event.get("body", {})
        else:
            body = event
        order_id = body.get("order_id", "")

        if not order_id:
            return _response(400, {"error": "order_id is required"})

        # Fetch the order
        order_resp = orders_table.get_item(Key={"order_id": order_id})
        order = order_resp.get("Item")
        if not order:
            return _response(404, {"error": f"Order {order_id} not found"})

        if order.get("status") == "cancelled":
            return _response(409, {"error": "Order is already cancelled"})

        # Parse items to restore stock
        items_raw = order.get("items", "[]")
        items = json.loads(items_raw) if isinstance(items_raw, str) else items_raw

        now = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        transact_items = []

        # Restore stock for each item
        for item in items:
            product_id = item.get("product_id", "")
            quantity = int(item.get("quantity", 0))
            if product_id and quantity > 0:
                transact_items.append({
                    "Update": {
                        "TableName": PRODUCTS_TABLE_NAME,
                        "Key": {"product_id": {"S": product_id}},
                        "UpdateExpression": "SET stock = stock + :qty",
                        "ExpressionAttributeValues": {
                            ":qty": {"N": str(quantity)},
                        },
                    }
                })

        # Update order status to cancelled
        transact_items.append({
            "Update": {
                "TableName": ORDERS_TABLE_NAME,
                "Key": {"order_id": {"S": order_id}},
                "UpdateExpression": "SET #s = :status, updated_at = :now",
                "ExpressionAttributeNames": {"#s": "status"},
                "ExpressionAttributeValues": {
                    ":status": {"S": "cancelled"},
                    ":now": {"S": now},
                },
            }
        })

        dynamodb_client.transact_write_items(TransactItems=transact_items)

        return _response(200, {
            "order_id": order_id,
            "status": "cancelled",
            "updated_at": now,
        })

    except Exception as e:
        logger.error("cancel_order error: %s", e)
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
