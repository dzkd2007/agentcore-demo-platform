"""Memory API route handlers.

GET  /api/memory/{sessionId}/short-term  — list session events (short-term memory)
GET  /api/memory/long-term               — retrieve long-term memory records
DELETE /api/memory/{sessionId}/short-term/{eventId}  — delete a short-term event
DELETE /api/memory/long-term/{recordId}              — delete a long-term record

Requirements:
  2.4: Right panel shows AgentCore Memory content per session
  2.5: Each memory entry displayed as a single row
  2.6: Delete button per memory entry calls AgentCore Memory API
"""

import json
import logging
import os
import re
from urllib.parse import unquote

import boto3

from backend.lambda_gateway.handler import AppError, extract_username

logger = logging.getLogger(__name__)

_REGION = os.environ.get("AWS_REGION", "us-east-1")
_MEMORY_ID = os.environ.get("MEMORY_AGENT_ID", "")

# Namespace templates — {actorId} and {sessionId} are replaced at query time
_LTM_NS_TEMPLATES = {
    "preference": "preference/{actorId}/{sessionId}",
    "semantic": "semantic/{actorId}/{sessionId}",
    "summary": "summary/{actorId}/{sessionId}",
}


def _get_client():
    return boto3.client("bedrock-agentcore", region_name=_REGION)


# ---------------------------------------------------------------------------
# Short-term memory (session events)
# ---------------------------------------------------------------------------

def _handle_get_short_term(event: dict, session_id: str) -> dict:
    """GET /api/memory/{sessionId}/short-term — ListEvents."""
    if not _MEMORY_ID:
        return _ok({"events": []})

    actor_id = extract_username(event)
    client = _get_client()

    try:
        response = client.list_events(
            memoryId=_MEMORY_ID,
            actorId=actor_id,
            sessionId=session_id,
            includePayloads=True,
            maxResults=100,
        )
    except Exception as exc:
        logger.error("ListEvents failed: session=%s actor=%s: %s", session_id, actor_id, exc)
        return _ok({"events": []})

    events = []
    for ev in response.get("events", []):
        content = ""
        role = ""
        tool_name = None
        for p in ev.get("payload", []):
            # Conversational payload — text is a nested JSON string
            conv = p.get("conversational", {})
            if conv:
                role = (conv.get("role") or "").lower()
                raw_text = conv.get("content", {}).get("text", "")
                # Parse the nested JSON to extract actual message content
                try:
                    inner = json.loads(raw_text)
                    msg = inner.get("message", {})
                    role = (msg.get("role") or role).lower()
                    parts = msg.get("content", [])
                    if isinstance(parts, list):
                        texts = []
                        for part in parts:
                            if isinstance(part, dict):
                                if "text" in part:
                                    texts.append(part["text"])
                                elif "toolUse" in part:
                                    tu = part["toolUse"]
                                    tool_name = tu.get("name", "")
                                    texts.append(f"[Tool: {tool_name}]")
                                elif "toolResult" in part:
                                    texts.append("[Tool Result]")
                        content = " ".join(texts) if texts else raw_text
                    else:
                        content = str(parts)
                except (json.JSONDecodeError, TypeError):
                    content = raw_text
                break
            # Blob payload — agent state or session metadata
            blob = p.get("blob")
            if blob:
                blob_str = blob if isinstance(blob, str) else str(blob)
                try:
                    parsed = json.loads(blob_str)
                    if "session_type" in parsed:
                        role = "system"
                        content = f"Session created"
                        continue  # skip session metadata events
                    elif "agent_id" in parsed:
                        continue  # skip agent state snapshots
                    else:
                        role = "system"
                        content = blob_str[:200]
                except (json.JSONDecodeError, TypeError):
                    role = "system"
                    content = blob_str[:200]
                break

        # Skip internal events (agent state, session metadata)
        if not content:
            continue

        events.append({
            "eventId": ev.get("eventId", ""),
            "sessionId": session_id,
            "role": role,
            "content": content,
            "timestamp": str(ev.get("eventTimestamp", "")),
            "toolName": tool_name,
        })

    return _ok({"events": events})


def _handle_delete_short_term(event: dict, session_id: str, event_id: str) -> dict:
    """DELETE /api/memory/{sessionId}/short-term/{eventId}."""
    if not _MEMORY_ID:
        raise AppError(400, "NO_MEMORY", "Memory not configured")

    actor_id = extract_username(event)
    client = _get_client()

    try:
        client.delete_event(
            memoryId=_MEMORY_ID,
            actorId=actor_id,
            sessionId=session_id,
            eventId=event_id,
        )
    except Exception as exc:
        logger.error("DeleteEvent failed: %s", exc)
        raise AppError(500, "DELETE_EVENT_FAILED", f"Failed to delete event: {exc}")

    return _ok({"message": "Event deleted"})


# ---------------------------------------------------------------------------
# Long-term memory (cross-session insights)
# ---------------------------------------------------------------------------

def _handle_get_long_term(event: dict) -> dict:
    """GET /api/memory/long-term — list or search long-term memory records.

    Query params:
      - sessionId (required): scope to this session's namespaces
      - query: semantic search text (optional)
      - type: filter by strategy type — preference, semantic, summary (optional)
    """
    if not _MEMORY_ID:
        return _ok({"records": []})

    client = _get_client()
    qs = event.get("queryStringParameters") or {}
    query = qs.get("query", "")
    session_id = qs.get("sessionId", "")
    type_filter = qs.get("type", "")  # preference | semantic | summary | ""
    actor_id = extract_username(event)

    if not session_id:
        return _ok({"records": []})

    # Build namespace list based on type filter
    if type_filter and type_filter in _LTM_NS_TEMPLATES:
        ns_map = {type_filter: _LTM_NS_TEMPLATES[type_filter]}
    else:
        ns_map = _LTM_NS_TEMPLATES

    all_records = []
    for rec_type, ns_template in ns_map.items():
        ns = ns_template.replace("{actorId}", actor_id).replace("{sessionId}", session_id)
        try:
            if query:
                resp = client.retrieve_memory_records(
                    memoryId=_MEMORY_ID,
                    namespace=ns,
                    searchCriteria={"searchQuery": query, "topK": 20},
                    maxResults=20,
                )
            else:
                resp = client.list_memory_records(
                    memoryId=_MEMORY_ID,
                    namespace=ns,
                    maxResults=50,
                )
        except Exception as exc:
            logger.warning("LTM fetch failed for ns %s: %s", ns, exc)
            continue

        for rec in resp.get("memoryRecordSummaries", []):
            all_records.append({
                "recordId": rec.get("memoryRecordId", ""),
                "content": rec.get("content", {}).get("text", ""),
                "type": rec_type,
                "namespace": ", ".join(rec.get("namespaces", [ns])),
                "relevanceScore": rec.get("score"),
                "createdAt": str(rec.get("createdAt", "")),
                "updatedAt": "",
            })

    return _ok({"records": all_records})


def _handle_delete_long_term(event: dict, record_id: str) -> dict:
    """DELETE /api/memory/long-term/{recordId}."""
    if not _MEMORY_ID:
        raise AppError(400, "NO_MEMORY", "Memory not configured")

    client = _get_client()
    try:
        client.delete_memory_record(
            memoryId=_MEMORY_ID,
            memoryRecordId=record_id,
        )
        return _ok({"message": "Record deleted"})
    except Exception as exc:
        logger.error("DeleteMemoryRecord failed: %s", exc)
        raise AppError(500, "DELETE_RECORD_FAILED", f"Failed to delete record: {exc}")


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _ok(body: dict) -> dict:
    return {
        "statusCode": 200,
        "headers": {"Content-Type": "application/json", "Access-Control-Allow-Origin": "*"},
        "body": json.dumps(body, ensure_ascii=False, default=str),
    }


# ---------------------------------------------------------------------------
# Public dispatch (called from router)
# ---------------------------------------------------------------------------

_SHORT_TERM_GET = re.compile(r"^/api/memory/([^/]+)/short-term$")
_SHORT_TERM_DELETE = re.compile(r"^/api/memory/([^/]+)/short-term/([^/]+)$")
_LONG_TERM_GET = re.compile(r"^/api/memory/long-term$")
_LONG_TERM_DELETE = re.compile(r"^/api/memory/long-term/([^/]+)$")


def handle_get_memory(event: dict, path: str) -> dict:
    m = _SHORT_TERM_GET.match(path)
    if m:
        return _handle_get_short_term(event, session_id=m.group(1))
    m = _LONG_TERM_GET.match(path)
    if m:
        return _handle_get_long_term(event)
    raise AppError(404, "NOT_FOUND", f"Memory route not found: GET {path}")


def handle_delete_memory(event: dict, path: str) -> dict:
    m = _SHORT_TERM_DELETE.match(path)
    if m:
        return _handle_delete_short_term(event, session_id=unquote(m.group(1)), event_id=unquote(m.group(2)))
    m = _LONG_TERM_DELETE.match(path)
    if m:
        return _handle_delete_long_term(event, record_id=unquote(m.group(1)))
    raise AppError(404, "NOT_FOUND", f"Memory route not found: DELETE {path}")
