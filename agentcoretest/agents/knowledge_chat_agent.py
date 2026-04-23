"""Knowledge Chat Agent — deployed on AgentCore Runtime.

Uses Strands Agents SDK with Claude Sonnet 4 model, integrates:
- search_knowledge_base tool (Bedrock KB Retrieve API)
- upload_document tool (S3 upload + KB sync)
- AgentCore Memory (AgentCoreMemorySessionManager)
- Bedrock Guardrail (dynamic per-session switching via update_config)

Requirements: 3.1, 3.2, 3.3, 3.4, 3.5, 3.8, 3.9
"""

from __future__ import annotations

import base64
import logging
import os
import uuid
from typing import Any

import boto3
from strands import Agent, tool
from strands.models import BedrockModel

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Configuration (sourced from environment variables at runtime)
# ---------------------------------------------------------------------------
_REGION = os.environ.get("AWS_REGION", "us-east-1")
_KB_ID = os.environ.get("KNOWLEDGE_BASE_ID", "")
_KB_DOCS_BUCKET = os.environ.get("KB_DOCS_BUCKET", "")
_MODEL_ID = os.environ.get(
    "MODEL_ID", "us.anthropic.claude-sonnet-4-20250514-v1:0"
)

SYSTEM_PROMPT = (
    "你是一个知识库助手，可以帮助用户进行普通聊天、知识库检索和文档上传。\n"
    "当用户的问题与知识库内容相关时，请使用 search_knowledge_base 工具检索相关文档并基于检索结果回答。\n"
    "当用户要求上传文档时，请使用 upload_document 工具将文档存入知识库。\n"
    "对于普通聊天问题，直接使用你的知识回答即可。\n"
    "请始终使用中文回答。"
)


# ---------------------------------------------------------------------------
# Tool: search_knowledge_base  (Req 3.3)
# ---------------------------------------------------------------------------
@tool
def search_knowledge_base(query: str, max_results: int = 5) -> dict:
    """Search the Bedrock Knowledge Base for documents relevant to the query.

    Args:
        query: The search query string to find relevant documents.
        max_results: Maximum number of results to return (default 5, max 10).

    Returns:
        dict: Search results containing matched documents with text excerpts
              and relevance scores.
    """
    kb_id = _KB_ID or os.environ.get("KNOWLEDGE_BASE_ID", "")
    if not kb_id:
        return {"error": "KNOWLEDGE_BASE_ID is not configured"}

    max_results = min(max(1, max_results), 10)

    client = boto3.client("bedrock-agent-runtime", region_name=_REGION)

    try:
        response = client.retrieve(
            knowledgeBaseId=kb_id,
            retrievalQuery={"text": query},
            retrievalConfiguration={
                "vectorSearchConfiguration": {
                    "numberOfResults": max_results,
                }
            },
        )

        results = []
        for item in response.get("retrievalResults", []):
            content = item.get("content", {})
            location = item.get("location", {})
            results.append(
                {
                    "text": content.get("text", ""),
                    "score": float(item.get("score", 0.0)),
                    "source": location.get("s3Location", {}).get("uri", ""),
                }
            )

        return {
            "query": query,
            "resultCount": len(results),
            "results": results,
        }
    except Exception as exc:
        logger.error("search_knowledge_base failed: %s", exc)
        return {"error": str(exc)}


# ---------------------------------------------------------------------------
# Tool: upload_document  (Req 3.4)
# ---------------------------------------------------------------------------
@tool
def upload_document(
    filename: str,
    content_base64: str,
    content_type: str = "application/octet-stream",
) -> dict:
    """Upload a document to the S3 knowledge base bucket and trigger KB sync.

    Args:
        filename: Name of the file to upload.
        content_base64: Base64-encoded file content.
        content_type: MIME type of the file (default application/octet-stream).

    Returns:
        dict: Upload result with S3 key and sync status.
    """
    bucket = _KB_DOCS_BUCKET or os.environ.get("KB_DOCS_BUCKET", "")
    if not bucket:
        return {"error": "KB_DOCS_BUCKET is not configured"}

    try:
        file_bytes = base64.b64decode(content_base64)
    except Exception:
        return {"error": "Invalid base64 content"}

    s3_key = f"uploads/{uuid.uuid4().hex[:8]}_{filename}"

    s3_client = boto3.client("s3", region_name=_REGION)
    try:
        s3_client.put_object(
            Bucket=bucket,
            Key=s3_key,
            Body=file_bytes,
            ContentType=content_type,
        )
    except Exception as exc:
        logger.error("S3 upload failed: %s", exc)
        return {"error": f"S3 upload failed: {exc}"}

    # Trigger Knowledge Base sync (start ingestion job)
    sync_status = _trigger_kb_sync()

    return {
        "bucket": bucket,
        "key": s3_key,
        "filename": filename,
        "sizeBytes": len(file_bytes),
        "syncStatus": sync_status,
    }


def _trigger_kb_sync() -> str:
    """Start a Bedrock Knowledge Base ingestion job to sync new documents."""
    kb_id = _KB_ID or os.environ.get("KNOWLEDGE_BASE_ID", "")
    if not kb_id:
        return "skipped — no KNOWLEDGE_BASE_ID"

    try:
        client = boto3.client("bedrock-agent", region_name=_REGION)
        # List data sources to find the one associated with this KB
        ds_resp = client.list_data_sources(knowledgeBaseId=kb_id, maxResults=1)
        data_sources = ds_resp.get("dataSourceSummaries", [])
        if not data_sources:
            return "skipped — no data source found"

        ds_id = data_sources[0]["dataSourceId"]
        client.start_ingestion_job(
            knowledgeBaseId=kb_id,
            dataSourceId=ds_id,
        )
        return "ingestion_started"
    except Exception as exc:
        logger.warning("KB sync trigger failed (non-fatal): %s", exc)
        return f"sync_trigger_failed: {exc}"


# ---------------------------------------------------------------------------
# Agent factory  (Req 3.1, 3.2, 3.5, 3.8, 3.9)
# ---------------------------------------------------------------------------
def create_knowledge_chat_agent(
    *,
    session_id: str | None = None,
    actor_id: str | None = None,
    guardrail_id: str | None = None,
    guardrail_version: str | None = None,
    memory_id: str | None = None,
) -> Agent:
    """Create a Knowledge Chat Agent instance.

    Args:
        session_id: Session identifier for AgentCore Memory.
        actor_id: Actor identifier for AgentCore Memory.
        guardrail_id: Optional Bedrock Guardrail ID for content filtering.
        guardrail_version: Optional Guardrail version (default "DRAFT").
        memory_id: AgentCore Memory resource ID.

    Returns:
        A configured Strands Agent ready to handle knowledge chat requests.
    """
    # --- Model with optional Guardrail (Req 3.8) ---
    model_kwargs: dict[str, Any] = {
        "model_id": _MODEL_ID,
        "region_name": _REGION,
    }
    if guardrail_id:
        model_kwargs["guardrail_id"] = guardrail_id
        model_kwargs["guardrail_version"] = guardrail_version or "DRAFT"

    bedrock_model = BedrockModel(**model_kwargs)

    # --- AgentCore Memory session manager ---
    session_manager = None
    mem_id = memory_id or os.environ.get("AGENTCORE_MEMORY_ID", "")
    if mem_id and session_id:
        try:
            from bedrock_agentcore.memory.integrations.strands.config import (
                AgentCoreMemoryConfig,
            )
            from bedrock_agentcore.memory.integrations.strands.session_manager import (
                AgentCoreMemorySessionManager,
            )

            agentcore_memory_config = AgentCoreMemoryConfig(
                memory_id=mem_id,
                session_id=session_id,
                actor_id=actor_id or "default_actor",
            )
            session_manager = AgentCoreMemorySessionManager(
                agentcore_memory_config=agentcore_memory_config,
                region_name=_REGION,
            )
        except Exception as exc:
            logger.warning("AgentCore Memory init failed (non-fatal): %s", exc)

    # --- Build Agent ---
    agent_kwargs: dict[str, Any] = {
        "model": bedrock_model,
        "tools": [search_knowledge_base, upload_document],
        "system_prompt": SYSTEM_PROMPT,
    }
    if session_manager is not None:
        agent_kwargs["session_manager"] = session_manager

    return Agent(**agent_kwargs)


def update_guardrail(
    agent: Agent,
    guardrail_id: str | None,
    guardrail_version: str | None = None,
) -> None:
    """Dynamically switch the Guardrail on an existing agent (Req 3.9).

    Uses BedrockModel.update_config() to change guardrail settings
    without recreating the agent.
    """
    config_update: dict[str, Any] = {}
    if guardrail_id:
        config_update["guardrail_id"] = guardrail_id
        config_update["guardrail_version"] = guardrail_version or "DRAFT"
    else:
        # Clear guardrail
        config_update["guardrail_id"] = None
        config_update["guardrail_version"] = None

    agent.model.update_config(**config_update)
