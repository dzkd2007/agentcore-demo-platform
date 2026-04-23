"""create_product Lambda — Create a new product in the products table.

Used by web_browser tool to persist Amazon search results into the DB.
Generates product_id, fills stock with random positive integer,
marks source as 'amazon_search'.

Requirements:
  4.3: E-Commerce Agent tool — create_product
  4.4: DynamoDB products table structure
"""

import json
import logging
import os
import random
import time
import uuid

import boto3

logger = logging.getLogger(__name__)
logger.setLevel(logging.INFO)

PRODUCTS_TABLE_NAME = os.environ.get("PRODUCTS_TABLE_NAME", "agentcore-demo-products")
dynamodb = boto3.resource("dynamodb")
table = dynamodb.Table(PRODUCTS_TABLE_NAME)


def handler(event, context):
    """Lambda entry point for create_product tool."""
    try:
        if "body" in event:
            body = json.loads(event.get("body", "{}")) if isinstance(event.get("body"), str) else event.get("body", {})
        else:
            body = event
        name = body.get("name", "")
        manufacturer = body.get("manufacturer", "")

        if not name:
            return _response(400, {"error": "name is required"})

        now = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        product_id = f"PROD-{uuid.uuid4().hex[:8]}"

        item = {
            "product_id": product_id,
            "name": name,
            "manufacturer": manufacturer,
            "price": body.get("price", 0),
            "stock": random.randint(10, 500),
            "specs": body.get("specs", {}),
            "category": body.get("category", ""),
            "description": body.get("description", ""),
            "source": "amazon_search",
            "source_url": body.get("source_url", ""),
            "image_url": body.get("image_url", ""),
            "created_at": now,
        }

        table.put_item(Item=item)

        return _response(201, {"product": {
            "product_id": product_id,
            "name": name,
            "manufacturer": manufacturer,
            "price": float(item["price"]),
            "stock": item["stock"],
            "category": item["category"],
            "source": "amazon_search",
            "created_at": now,
        }})

    except Exception as e:
        logger.error("create_product error: %s", e)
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
