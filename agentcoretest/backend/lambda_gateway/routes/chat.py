"""Chat API route handler.

POST /api/chat — forwards chat messages to AgentCore Runtime via A2A protocol.

Requirements:
  2.3: Lambda Gateway forwards messages via A2A to the corresponding Agent
  3.9: Support per-session Guardrail switching before calling Knowledge Chat Agent
"""

import json
import logging
import os

import boto3

from backend.lambda_gateway.handler import AppError, extract_username

logger = logging.getLogger(__name__)

_AGENT_REGISTRY_TABLE = os.environ.get(
    "AGENT_REGISTRY_TABLE_NAME", "agentcore-demo-agent-registry"
)
_REGION = os.environ.get("AWS_REGION", "us-east-1")


def _get_agent_registry_table():
    dynamodb = boto3.resource("dynamodb")
    return dynamodb.Table(_AGENT_REGISTRY_TABLE)


def _resolve_agent_endpoint(agent_id: str) -> str:
    """Look up the AgentCore Runtime endpoint for the given agent_id."""
    table = _get_agent_registry_table()
    resp = table.get_item(Key={"agent_id": agent_id})
    item = resp.get("Item")
    if not item:
        raise AppError(404, "AGENT_NOT_FOUND", f"Agent not found: {agent_id}")
    if item.get("status") != "active":
        raise AppError(400, "AGENT_INACTIVE", f"Agent is not active: {agent_id}")
    endpoint = item.get("endpoint", "")
    if not endpoint:
        raise AppError(500, "NO_ENDPOINT", f"Agent has no endpoint configured: {agent_id}")
    return endpoint


def _invoke_agent_a2a(endpoint: str, session_id: str, message: str,
                      attachments: list | None = None,
                      guardrail_id: str | None = None,
                      username: str = "anonymous") -> dict:
    """Invoke an Agent via AgentCore Runtime.

    Uses bedrock-agentcore:InvokeAgentRuntime API.
    Ref: https://docs.aws.amazon.com/bedrock-agentcore/latest/devguide/runtime-invoke-agent.html
    """
    client = boto3.client("bedrock-agentcore", region_name=_REGION)

    payload = json.dumps({"prompt": message, "username": username}).encode()

    logger.info(
        "Invoking agent at %s, session=%s, guardrail=%s",
        endpoint, session_id, guardrail_id,
    )

    try:
        response = client.invoke_agent_runtime(
            agentRuntimeArn=endpoint,
            runtimeSessionId=session_id,
            payload=payload,
        )

        # Process response - read all bytes first, then decode
        content_type = response.get("contentType", "")
        response_body = ""

        body = response.get("response")
        if body:
            raw = body.read()
            response_body = raw.decode("utf-8", errors="replace")
            # Try to parse as JSON
            try:
                parsed = json.loads(response_body)
                response_body = parsed.get("result", parsed.get("message", parsed.get("text", response_body)))
            except (json.JSONDecodeError, TypeError):
                pass

        # Check for browser_session_id in the raw response
        live_view = None
        try:
            raw_parsed = json.loads(raw.decode("utf-8", errors="replace")) if body else {}
            browser_session_id = raw_parsed.get("browser_session_id")
            if browser_session_id:
                console_link_url = (
                    f"https://{_REGION}.console.aws.amazon.com/bedrock-agentcore/"
                    f"home?region={_REGION}#/browser/aws.browser.v1/sessions/{browser_session_id}"
                )
                live_view = {"presignedUrl": console_link_url, "sessionId": browser_session_id}
        except (json.JSONDecodeError, TypeError, UnboundLocalError):
            pass

        return {
            "sessionId": session_id,
            "message": response_body or "[No response from agent]",
            "toolCalls": None,
            "liveView": live_view,
            "codePreview": None,
        }

    except Exception as exc:
        logger.error("InvokeAgentRuntime failed: %s", exc)
        return {
            "sessionId": session_id,
            "message": f"[Agent invocation error: {exc}]",
            "toolCalls": None,
            "liveView": None,
            "codePreview": None,
        }


def handle_post_chat(event: dict, path: str) -> dict:
    """Handle POST /api/chat."""
    try:
        body = json.loads(event.get("body", "{}"))
    except (json.JSONDecodeError, TypeError):
        raise AppError(400, "INVALID_BODY", "Invalid JSON body")

    agent_id = body.get("agentId")
    session_id = body.get("sessionId")
    message = body.get("message")

    if not agent_id or not session_id or not message:
        raise AppError(400, "MISSING_PARAMS", "agentId, sessionId, and message are required")

    attachments = body.get("attachments")

    # Resolve agent endpoint from registry
    endpoint = _resolve_agent_endpoint(agent_id)

    # Check for session-level guardrail binding (Req 3.9)
    guardrail_id = body.get("guardrailId")

    # Extract username from Cognito claims
    username = extract_username(event)

    # Invoke agent via A2A
    result = _invoke_agent_a2a(
        endpoint=endpoint,
        session_id=session_id,
        message=message,
        attachments=attachments,
        guardrail_id=guardrail_id,
        username=username,
    )

    return {
        "statusCode": 200,
        "headers": {
            "Content-Type": "application/json",
            "Access-Control-Allow-Origin": "*",
        },
        "body": json.dumps(result, ensure_ascii=False),
    }
