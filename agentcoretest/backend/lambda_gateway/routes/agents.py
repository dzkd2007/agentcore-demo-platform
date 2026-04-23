"""Agent list API route handler.

GET /api/agents — returns all active agents from agent_registry DynamoDB table.

Requirements:
  1.7:  Web Portal reads Agent list from Agent Registry
  11.4: Web Portal periodically reads Agent list and updates sidebar
"""

import json
import logging
import os

import boto3
from boto3.dynamodb.conditions import Attr

logger = logging.getLogger(__name__)

_TABLE_NAME = os.environ.get("AGENT_REGISTRY_TABLE_NAME", "agentcore-demo-agent-registry")


def _get_table():
    dynamodb = boto3.resource("dynamodb")
    return dynamodb.Table(_TABLE_NAME)


def handle_get_agents(event: dict, path: str) -> dict:
    """Return all active agents from agent_registry."""
    table = _get_table()

    response = table.scan(
        FilterExpression=Attr("status").eq("active"),
        ProjectionExpression="agent_id, #n, description, agent_type, #s",
        ExpressionAttributeNames={"#n": "name", "#s": "status"},
    )

    agents = response.get("Items", [])

    return {
        "statusCode": 200,
        "headers": {
            "Content-Type": "application/json",
            "Access-Control-Allow-Origin": "*",
        },
        "body": json.dumps({"agents": agents}, ensure_ascii=False),
    }
