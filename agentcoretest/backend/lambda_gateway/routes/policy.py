"""Policy API route handlers (admin-only).

POST   /api/policy/generate  — NL to Cedar code generation
POST   /api/policy           — create/update Cedar Policy
GET    /api/policy           — list all policies
DELETE /api/policy/{id}      — delete a policy

Requirements: 6.5, 6.6, 6.7, 6.8
"""

import json
import logging
import os
import re

import boto3

from backend.lambda_gateway.handler import AppError

logger = logging.getLogger(__name__)

_REGION = os.environ.get("AWS_REGION", "us-east-1")
_POLICY_STORE_ID = os.environ.get("AGENTCORE_POLICY_STORE_ID", "")
_GATEWAY_ID = os.environ.get("AGENTCORE_GATEWAY_ID", "")

_DELETE_PATH_RE = re.compile(r"^/api/policy/(?!generate)([^/]+)$")


def _get_agentcore_client():
    """Return a boto3 client for AgentCore Policy operations."""
    return boto3.client("bedrock-agentcore", region_name=_REGION)


def _response(status_code: int, body: dict) -> dict:
    return {
        "statusCode": status_code,
        "headers": {
            "Content-Type": "application/json",
            "Access-Control-Allow-Origin": "*",
            "Access-Control-Allow-Headers": "Content-Type,Authorization",
            "Access-Control-Allow-Methods": "GET,POST,PUT,DELETE,OPTIONS",
        },
        "body": json.dumps(body, ensure_ascii=False),
    }


def handle_post_policy_generate(event: dict, path: str) -> dict:
    """POST /api/policy/generate — NL → Cedar code (Req 6.5).

    Request body: {"description": "...", "gatewayId": "..."}
    Response: {"cedarCode": "..."}
    """
    body = json.loads(event.get("body") or "{}")
    description = body.get("description", "").strip()
    gateway_id = body.get("gatewayId", _GATEWAY_ID)

    if not description:
        raise AppError(400, "VALIDATION_ERROR", "description is required")

    client = _get_agentcore_client()

    try:
        resp = client.generate_policy(
            policyStoreId=_POLICY_STORE_ID,
            gatewayId=gateway_id,
            description=description,
        )
        cedar_code = resp.get("cedarCode", resp.get("policy", ""))
    except client.exceptions.ValidationException as exc:
        raise AppError(400, "VALIDATION_ERROR", str(exc))
    except Exception as exc:
        logger.error("generate_policy failed: %s", exc)
        raise AppError(502, "POLICY_GENERATE_FAILED", f"Failed to generate Cedar code: {exc}")

    return _response(200, {"cedarCode": cedar_code})


def handle_post_policy(event: dict, path: str) -> dict:
    """POST /api/policy — create or update a Cedar Policy (Req 6.6).

    Request body: {"name": "...", "gatewayId": "...", "cedarCode": "...", "policyId": "..." (optional)}
    """
    body = json.loads(event.get("body") or "{}")
    name = body.get("name", "").strip()
    gateway_id = body.get("gatewayId", _GATEWAY_ID)
    cedar_code = body.get("cedarCode", "").strip()
    policy_id = body.get("policyId")

    if not name:
        raise AppError(400, "VALIDATION_ERROR", "name is required")
    if not cedar_code:
        raise AppError(400, "VALIDATION_ERROR", "cedarCode is required")

    client = _get_agentcore_client()

    try:
        if policy_id:
            # Update existing policy
            resp = client.update_policy(
                policyStoreId=_POLICY_STORE_ID,
                policyId=policy_id,
                gatewayId=gateway_id,
                name=name,
                cedarCode=cedar_code,
            )
        else:
            # Create new policy
            resp = client.create_policy(
                policyStoreId=_POLICY_STORE_ID,
                gatewayId=gateway_id,
                name=name,
                cedarCode=cedar_code,
            )
    except client.exceptions.ValidationException as exc:
        raise AppError(400, "VALIDATION_ERROR", str(exc))
    except Exception as exc:
        logger.error("create/update policy failed: %s", exc)
        raise AppError(502, "POLICY_SAVE_FAILED", f"Failed to save policy: {exc}")

    return _response(200, {
        "policyId": resp.get("policyId", policy_id or ""),
        "name": name,
        "gatewayId": gateway_id,
        "status": "active",
        "message": "Policy saved successfully",
    })


def handle_get_policy(event: dict, path: str) -> dict:
    """GET /api/policy — list policies (Req 6.7).

    Query params: gatewayId (optional)
    """
    qs = event.get("queryStringParameters") or {}
    gateway_id = qs.get("gatewayId", _GATEWAY_ID)

    client = _get_agentcore_client()

    try:
        kwargs = {"policyStoreId": _POLICY_STORE_ID}
        if gateway_id:
            kwargs["gatewayId"] = gateway_id

        resp = client.list_policies(**kwargs)
        raw_policies = resp.get("policies", [])
    except Exception as exc:
        logger.error("list_policies failed: %s", exc)
        raw_policies = []

    policies = []
    for p in raw_policies:
        policies.append({
            "policyId": p.get("policyId", ""),
            "name": p.get("name", ""),
            "gatewayId": p.get("gatewayId", ""),
            "cedarCode": p.get("cedarCode", ""),
            "status": p.get("status", "active"),
            "createdAt": p.get("createdAt", ""),
        })

    return _response(200, {"policies": policies})


def handle_delete_policy(event: dict, path: str) -> dict:
    """DELETE /api/policy/{policyId} (Req 6.7)."""
    m = _DELETE_PATH_RE.match(path)
    if not m:
        raise AppError(400, "VALIDATION_ERROR", "policyId is required in path")

    policy_id = m.group(1)
    client = _get_agentcore_client()

    try:
        client.delete_policy(
            policyStoreId=_POLICY_STORE_ID,
            policyId=policy_id,
        )
    except client.exceptions.ResourceNotFoundException:
        raise AppError(404, "NOT_FOUND", f"Policy {policy_id} not found")
    except Exception as exc:
        logger.error("delete_policy failed: %s", exc)
        raise AppError(502, "POLICY_DELETE_FAILED", f"Failed to delete policy: {exc}")

    return _response(200, {"message": "Policy deleted", "policyId": policy_id})
