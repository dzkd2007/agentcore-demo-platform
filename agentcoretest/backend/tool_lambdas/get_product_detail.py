"""get_product_detail Lambda — Get full product info by product_id.

Returns complete product information including specs Map.

Requirement 4.3: E-Commerce Agent tool — get_product_detail
"""

import json
import logging
import os

import boto3

logger = logging.getLogger(__name__)
logger.setLevel(logging.INFO)

PRODUCTS_TABLE_NAME = os.environ.get("PRODUCTS_TABLE_NAME", "agentcore-demo-products")
dynamodb = boto3.resource("dynamodb")
table = dynamodb.Table(PRODUCTS_TABLE_NAME)


def handler(event, context):
    """Lambda entry point for get_product_detail tool."""
    try:
        if "body" in event:
            body = json.loads(event.get("body", "{}")) if isinstance(event.get("body"), str) else event.get("body", {})
        else:
            body = event
        product_id = body.get("product_id", "")

        if not product_id:
            return _response(400, {"error": "product_id is required"})

        response = table.get_item(Key={"product_id": product_id})
        item = response.get("Item")

        if not item:
            return _response(404, {"error": f"Product {product_id} not found"})

        # Convert Decimal types for JSON serialization
        product = {
            "product_id": item["product_id"],
            "name": item.get("name", ""),
            "manufacturer": item.get("manufacturer", ""),
            "price": float(item.get("price", 0)),
            "stock": int(item.get("stock", 0)),
            "specs": dict(item.get("specs", {})),
            "category": item.get("category", ""),
            "description": item.get("description", ""),
            "source": item.get("source", ""),
            "source_url": item.get("source_url", ""),
            "image_url": item.get("image_url", ""),
            "created_at": item.get("created_at", ""),
        }

        return _response(200, {"product": product})

    except Exception as e:
        logger.error("get_product_detail error: %s", e)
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
