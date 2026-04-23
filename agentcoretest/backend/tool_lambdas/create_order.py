"""create_order Lambda — Create order with transactional stock deduction.

Accepts order info (user_name, items), calculates total_amount,
uses DynamoDB transactions to atomically deduct stock and create order.
Returns error if stock is insufficient.

Requirements:
  4.3: E-Commerce Agent tool — create_order
  4.8: Deduct stock on order creation
"""

import json
import logging
import os
import time
import uuid
from decimal import Decimal

import boto3

logger = logging.getLogger(__name__)
logger.setLevel(logging.INFO)

PRODUCTS_TABLE_NAME = os.environ.get("PRODUCTS_TABLE_NAME", "agentcore-demo-products")
ORDERS_TABLE_NAME = os.environ.get("ORDERS_TABLE_NAME", "agentcore-demo-orders")
dynamodb_client = boto3.client("dynamodb")
dynamodb_resource = boto3.resource("dynamodb")
products_table = dynamodb_resource.Table(PRODUCTS_TABLE_NAME)


def handler(event, context):
    """Lambda entry point for create_order tool."""
    try:
        # Support both API Gateway format (body as string) and direct invocation (event is the body)
        if "body" in event:
            body = json.loads(event.get("body", "{}")) if isinstance(event.get("body"), str) else event.get("body", {})
        else:
            body = event
        logger.info("create_order event: %s", json.dumps(body, default=str)[:500])
        user_name = body.get("user_name", "")
        items = body.get("items", [])

        if not user_name:
            return _response(400, {"error": "user_name is required"})
        if not items:
            return _response(400, {"error": "items list is required and cannot be empty"})

        # Validate items and fetch current prices
        total_amount = Decimal("0")
        order_items = []
        transact_items = []
        now = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())

        for item in items:
            product_id = item.get("product_id", "")
            quantity = int(item.get("quantity", 0))
            if not product_id or quantity <= 0:
                return _response(400, {"error": f"Invalid item: product_id and positive quantity required"})

            # Fetch product to get price
            product_resp = products_table.get_item(Key={"product_id": product_id})
            product = product_resp.get("Item")
            if not product:
                return _response(404, {"error": f"Product {product_id} not found"})

            unit_price = Decimal(str(product.get("price", 0)))
            total_amount += unit_price * quantity
            order_items.append({
                "product_id": product_id,
                "quantity": quantity,
                "unit_price": str(unit_price),
            })

            # Transact: deduct stock with condition check (stock >= quantity)
            transact_items.append({
                "Update": {
                    "TableName": PRODUCTS_TABLE_NAME,
                    "Key": {"product_id": {"S": product_id}},
                    "UpdateExpression": "SET stock = stock - :qty",
                    "ConditionExpression": "stock >= :qty",
                    "ExpressionAttributeValues": {
                        ":qty": {"N": str(quantity)},
                    },
                }
            })

        # Generate order ID
        order_id = f"ORD-{int(time.time())}-{uuid.uuid4().hex[:6]}"

        # Transact: put order record
        transact_items.append({
            "Put": {
                "TableName": ORDERS_TABLE_NAME,
                "Item": {
                    "order_id": {"S": order_id},
                    "user_name": {"S": user_name},
                    "items": {"S": json.dumps(order_items, ensure_ascii=False)},
                    "total_amount": {"N": str(total_amount)},
                    "status": {"S": "pending"},
                    "created_at": {"S": now},
                    "updated_at": {"S": now},
                },
            }
        })

        # Execute transaction
        try:
            dynamodb_client.transact_write_items(TransactItems=transact_items)
        except dynamodb_client.exceptions.TransactionCanceledException as e:
            reasons = e.response.get("CancellationReasons", [])
            for reason in reasons:
                if reason.get("Code") == "ConditionalCheckFailed":
                    return _response(409, {"error": "库存不足，无法创建订单"})
            raise

        order = {
            "order_id": order_id,
            "user_name": user_name,
            "items": order_items,
            "total_amount": float(total_amount),
            "status": "pending",
            "created_at": now,
            "updated_at": now,
        }
        return _response(201, {"order": order})

    except Exception as e:
        logger.error("create_order error: %s", e)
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
