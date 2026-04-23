"""query_products Lambda — Query DynamoDB products table.

Supports search by name and/or manufacturer.
Returns product list (product_id, name, manufacturer, price, stock).

Requirement 4.3: E-Commerce Agent tool — query_products
"""

import json
import logging
import os

import boto3
from boto3.dynamodb.conditions import Attr

logger = logging.getLogger(__name__)
logger.setLevel(logging.INFO)

PRODUCTS_TABLE_NAME = os.environ.get("PRODUCTS_TABLE_NAME", "agentcore-demo-products")
dynamodb = boto3.resource("dynamodb")
table = dynamodb.Table(PRODUCTS_TABLE_NAME)


def handler(event, context):
    """Lambda entry point for query_products tool."""
    try:
        if "body" in event:
            body = json.loads(event.get("body", "{}")) if isinstance(event.get("body"), str) else event.get("body", {})
        else:
            body = event
        name = body.get("name", "")
        manufacturer = body.get("manufacturer", "")

        scan_kwargs = {}
        filter_expressions = []

        if name:
            filter_expressions.append(Attr("name").contains(name))
        if manufacturer:
            filter_expressions.append(Attr("manufacturer").contains(manufacturer))

        if filter_expressions:
            combined = filter_expressions[0]
            for expr in filter_expressions[1:]:
                combined = combined & expr
            scan_kwargs["FilterExpression"] = combined

        items = []
        response = table.scan(**scan_kwargs)
        items.extend(response.get("Items", []))

        # Handle pagination
        while "LastEvaluatedKey" in response:
            scan_kwargs["ExclusiveStartKey"] = response["LastEvaluatedKey"]
            response = table.scan(**scan_kwargs)
            items.extend(response.get("Items", []))

        # Project to summary fields
        products = [
            {
                "product_id": item["product_id"],
                "name": item.get("name", ""),
                "manufacturer": item.get("manufacturer", ""),
                "price": float(item.get("price", 0)),
                "stock": int(item.get("stock", 0)),
            }
            for item in items
        ]

        return _response(200, {"products": products, "count": len(products)})

    except Exception as e:
        logger.error("query_products error: %s", e)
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
