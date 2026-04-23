"""Guardrail API route handlers (admin-only).

POST /api/guardrail                — create/update Bedrock Guardrail
GET  /api/guardrail                — list guardrails
PUT  /api/guardrail/session-binding — bind session to guardrail

Requirements: 6.9, 6.10, 6.11, 6.12, 6.13
"""

import json
import logging
import os

import boto3

from backend.lambda_gateway.handler import AppError

logger = logging.getLogger(__name__)

_REGION = os.environ.get("AWS_REGION", "us-east-1")
# DynamoDB table used to persist session→guardrail bindings
_SESSION_BINDING_TABLE = os.environ.get(
    "SESSION_BINDING_TABLE_NAME", "agentcore-demo-session-guardrail"
)
_DEFAULT_GUARDRAIL_KEY = "__DEFAULT__"


def _get_bedrock_client():
    """Return a boto3 Bedrock client for Guardrail management."""
    return boto3.client("bedrock", region_name=_REGION)


def _get_binding_table():
    """Return the DynamoDB Table resource for session-guardrail bindings."""
    dynamodb = boto3.resource("dynamodb", region_name=_REGION)
    return dynamodb.Table(_SESSION_BINDING_TABLE)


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


def _build_guardrail_params(body: dict) -> dict:
    """Build the kwargs dict for create/update Bedrock Guardrail API calls."""
    params: dict = {
        "name": body["name"],
        "blockedInputMessaging": body.get("blockedMessages", {}).get(
            "inputMessage", "Sorry, this request was blocked by the guardrail."
        ),
        "blockedOutputsMessaging": body.get("blockedMessages", {}).get(
            "outputMessage", "Sorry, the response was blocked by the guardrail."
        ),
    }

    if body.get("description"):
        params["description"] = body["description"]

    # Content filters (Req 6.11 — 6 categories, input/output strength)
    content_filters = body.get("contentFilters", [])
    if content_filters:
        filters_config = []
        for cf in content_filters:
            filters_config.append({
                "type": cf["category"],
                "inputStrength": cf.get("inputStrength", "MEDIUM"),
                "outputStrength": cf.get("outputStrength", "MEDIUM"),
            })
        params["contentPolicyConfig"] = {"filtersConfig": filters_config}

    # Denied topics
    denied_topics = body.get("deniedTopics", [])
    if denied_topics:
        topics_config = []
        for dt in denied_topics:
            topics_config.append({
                "name": dt.get("name", ""),
                "definition": dt.get("definition", ""),
                "examples": dt.get("examples", []),
                "type": "DENY",
            })
        params["topicPolicyConfig"] = {"topicsConfig": topics_config}

    # Word filters
    word_filters = body.get("wordFilters", {})
    if word_filters:
        word_config: dict = {}
        if word_filters.get("blockedWords"):
            word_config["wordsConfig"] = [
                {"text": w} for w in word_filters["blockedWords"]
            ]
        if word_filters.get("profanityFilter"):
            word_config["managedWordListsConfig"] = [{"type": "PROFANITY"}]
        if word_config:
            params["wordPolicyConfig"] = word_config

    # PII filters
    pii_filters = body.get("piiFilters", [])
    if pii_filters:
        pii_entities = []
        for pf in pii_filters:
            for pii_type in pf.get("types", []):
                pii_entities.append({
                    "type": pii_type,
                    "action": pf.get("action", "ANONYMIZE"),
                })
        if pii_entities:
            params["sensitiveInformationPolicyConfig"] = {
                "piiEntitiesConfig": pii_entities,
            }

    # Contextual grounding
    grounding = body.get("contextualGrounding", {})
    if grounding.get("enabled"):
        params["contextualGroundingPolicyConfig"] = {
            "filtersConfig": [
                {
                    "type": "GROUNDING",
                    "threshold": grounding.get("threshold", 0.7),
                },
                {
                    "type": "RELEVANCE",
                    "threshold": grounding.get("threshold", 0.7),
                },
            ]
        }

    return params


def handle_post_guardrail(event: dict, path: str) -> dict:
    """POST /api/guardrail — create or update Bedrock Guardrail (Req 6.9, 6.10, 6.11)."""
    body = json.loads(event.get("body") or "{}")
    name = body.get("name", "").strip()
    guardrail_id = body.get("guardrailId")

    if not name:
        raise AppError(400, "VALIDATION_ERROR", "name is required")

    client = _get_bedrock_client()
    params = _build_guardrail_params(body)

    try:
        if guardrail_id:
            resp = client.update_guardrail(guardrailIdentifier=guardrail_id, **params)
            result_id = guardrail_id
            version = resp.get("version", "DRAFT")
        else:
            resp = client.create_guardrail(**params)
            result_id = resp.get("guardrailId", "")
            version = resp.get("version", "DRAFT")
    except Exception as exc:
        logger.error("create/update guardrail failed: %s", exc)
        raise AppError(502, "GUARDRAIL_SAVE_FAILED", f"Failed to save guardrail: {exc}")

    # If this guardrail is marked as default, persist the binding
    if body.get("isDefault"):
        try:
            table = _get_binding_table()
            table.put_item(Item={
                "session_id": _DEFAULT_GUARDRAIL_KEY,
                "guardrail_id": result_id,
                "guardrail_version": version,
            })
        except Exception as exc:
            logger.warning("Failed to set default guardrail binding: %s", exc)

    return _response(200, {
        "guardrailId": result_id,
        "version": version,
        "name": name,
        "message": "Guardrail saved successfully",
    })


def handle_get_guardrail(event: dict, path: str) -> dict:
    """GET /api/guardrail — list all Bedrock Guardrails (Req 6.9)."""
    client = _get_bedrock_client()

    try:
        resp = client.list_guardrails()
        raw = resp.get("guardrails", [])
    except Exception as exc:
        logger.error("list_guardrails failed: %s", exc)
        raw = []

    guardrails = []
    for g in raw:
        guardrails.append({
            "guardrailId": g.get("id", ""),
            "name": g.get("name", ""),
            "description": g.get("description", ""),
            "status": g.get("status", ""),
            "version": g.get("version", "DRAFT"),
            "createdAt": g.get("createdAt", ""),
            "updatedAt": g.get("updatedAt", ""),
        })

    # Also fetch the default guardrail binding
    default_guardrail_id = None
    try:
        table = _get_binding_table()
        item = table.get_item(Key={"session_id": _DEFAULT_GUARDRAIL_KEY}).get("Item")
        if item:
            default_guardrail_id = item.get("guardrail_id")
    except Exception:
        pass

    return _response(200, {
        "guardrails": guardrails,
        "defaultGuardrailId": default_guardrail_id,
    })


def handle_put_session_binding(event: dict, path: str) -> dict:
    """PUT /api/guardrail/session-binding — bind session to guardrail (Req 6.12, 6.13).

    Request body: {"sessionId": "...", "guardrailId": "...", "guardrailVersion": "...", "isDefault": false}
    If isDefault is true, sets the default guardrail for new sessions.
    """
    body = json.loads(event.get("body") or "{}")
    session_id = body.get("sessionId", "").strip()
    guardrail_id = body.get("guardrailId", "").strip()
    guardrail_version = body.get("guardrailVersion", "DRAFT")
    is_default = body.get("isDefault", False)

    if not guardrail_id:
        raise AppError(400, "VALIDATION_ERROR", "guardrailId is required")

    table = _get_binding_table()

    try:
        # Bind specific session
        if session_id:
            table.put_item(Item={
                "session_id": session_id,
                "guardrail_id": guardrail_id,
                "guardrail_version": guardrail_version,
            })

        # Set as default for new sessions (Req 6.13)
        if is_default:
            table.put_item(Item={
                "session_id": _DEFAULT_GUARDRAIL_KEY,
                "guardrail_id": guardrail_id,
                "guardrail_version": guardrail_version,
            })
    except Exception as exc:
        logger.error("session binding failed: %s", exc)
        raise AppError(502, "BINDING_FAILED", f"Failed to bind session guardrail: {exc}")

    return _response(200, {
        "message": "Session guardrail binding updated",
        "sessionId": session_id or "(default)",
        "guardrailId": guardrail_id,
    })
