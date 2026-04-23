"""Unit tests for Knowledge Chat Agent.

Tests the agent factory, tool functions, and guardrail switching logic.
Requirements: 3.1, 3.2, 3.3, 3.4, 3.5, 3.8, 3.9
"""

from __future__ import annotations

import base64
import json
from unittest.mock import MagicMock, patch

import pytest

from agents.knowledge_chat_agent import (
    SYSTEM_PROMPT,
    _trigger_kb_sync,
    create_knowledge_chat_agent,
    search_knowledge_base,
    update_guardrail,
    upload_document,
)


# ---------------------------------------------------------------------------
# search_knowledge_base tool tests (Req 3.3)
# ---------------------------------------------------------------------------
class TestSearchKnowledgeBase:
    """Tests for the search_knowledge_base tool."""

    def test_returns_error_when_kb_id_not_configured(self):
        """Should return error when KNOWLEDGE_BASE_ID is not set."""
        from agents import knowledge_chat_agent as mod
        original = mod._KB_ID
        mod._KB_ID = ""
        try:
            with patch.dict("os.environ", {"KNOWLEDGE_BASE_ID": ""}, clear=False):
                result = mod.search_knowledge_base.__wrapped__(query="test")
        finally:
            mod._KB_ID = original

        assert "error" in result
        assert "KNOWLEDGE_BASE_ID" in result["error"]

    def test_search_returns_results(self):
        """Should return formatted results from Bedrock KB Retrieve API."""
        mock_response = {
            "retrievalResults": [
                {
                    "content": {"text": "Sample document text"},
                    "score": 0.95,
                    "location": {
                        "s3Location": {"uri": "s3://bucket/doc.pdf"}
                    },
                },
                {
                    "content": {"text": "Another document"},
                    "score": 0.80,
                    "location": {
                        "s3Location": {"uri": "s3://bucket/doc2.pdf"}
                    },
                },
            ]
        }

        with patch("agents.knowledge_chat_agent.boto3") as mock_boto3:
            mock_client = MagicMock()
            mock_boto3.client.return_value = mock_client
            mock_client.retrieve.return_value = mock_response

            with patch.dict(
                "os.environ", {"KNOWLEDGE_BASE_ID": "kb-123"}, clear=False
            ):
                from agents import knowledge_chat_agent as mod
                original = mod._KB_ID
                mod._KB_ID = "kb-123"
                try:
                    # Call the raw function directly
                    result = mod.search_knowledge_base.__wrapped__(
                        query="test query", max_results=5
                    )
                finally:
                    mod._KB_ID = original

            assert result["query"] == "test query"
            assert result["resultCount"] == 2
            assert result["results"][0]["text"] == "Sample document text"
            assert result["results"][0]["score"] == 0.95
            assert result["results"][1]["source"] == "s3://bucket/doc2.pdf"

    def test_search_clamps_max_results(self):
        """Should clamp max_results between 1 and 10."""
        with patch("agents.knowledge_chat_agent.boto3") as mock_boto3:
            mock_client = MagicMock()
            mock_boto3.client.return_value = mock_client
            mock_client.retrieve.return_value = {"retrievalResults": []}

            from agents import knowledge_chat_agent as mod
            original = mod._KB_ID
            mod._KB_ID = "kb-123"
            try:
                mod.search_knowledge_base.__wrapped__(
                    query="test", max_results=50
                )
            finally:
                mod._KB_ID = original

            call_args = mock_client.retrieve.call_args
            num_results = call_args[1]["retrievalConfiguration"][
                "vectorSearchConfiguration"
            ]["numberOfResults"]
            assert num_results == 10

    def test_search_handles_api_error(self):
        """Should return error dict when Bedrock API fails."""
        with patch("agents.knowledge_chat_agent.boto3") as mock_boto3:
            mock_client = MagicMock()
            mock_boto3.client.return_value = mock_client
            mock_client.retrieve.side_effect = Exception("API error")

            from agents import knowledge_chat_agent as mod
            original = mod._KB_ID
            mod._KB_ID = "kb-123"
            try:
                result = mod.search_knowledge_base.__wrapped__(query="test")
            finally:
                mod._KB_ID = original

            assert "error" in result
            assert "API error" in result["error"]


# ---------------------------------------------------------------------------
# upload_document tool tests (Req 3.4)
# ---------------------------------------------------------------------------
class TestUploadDocument:
    """Tests for the upload_document tool."""

    def test_returns_error_when_bucket_not_configured(self):
        """Should return error when KB_DOCS_BUCKET is not set."""
        from agents import knowledge_chat_agent as mod
        original = mod._KB_DOCS_BUCKET
        mod._KB_DOCS_BUCKET = ""
        try:
            with patch.dict("os.environ", {"KB_DOCS_BUCKET": ""}, clear=False):
                result = mod.upload_document.__wrapped__(
                    filename="test.txt",
                    content_base64=base64.b64encode(b"hello").decode(),
                )
        finally:
            mod._KB_DOCS_BUCKET = original

        assert "error" in result
        assert "KB_DOCS_BUCKET" in result["error"]

    def test_returns_error_for_invalid_base64(self):
        """Should return error for invalid base64 content."""
        from agents import knowledge_chat_agent as mod
        original = mod._KB_DOCS_BUCKET
        mod._KB_DOCS_BUCKET = "test-bucket"
        try:
            result = mod.upload_document.__wrapped__(
                filename="test.txt",
                content_base64="not-valid-base64!!!",
            )
        finally:
            mod._KB_DOCS_BUCKET = original

        assert "error" in result
        assert "base64" in result["error"].lower()

    def test_successful_upload(self):
        """Should upload to S3 and trigger KB sync."""
        content = b"Hello, knowledge base!"
        encoded = base64.b64encode(content).decode()

        with patch("agents.knowledge_chat_agent.boto3") as mock_boto3:
            mock_s3 = MagicMock()
            mock_boto3.client.return_value = mock_s3

            from agents import knowledge_chat_agent as mod
            orig_bucket = mod._KB_DOCS_BUCKET
            orig_kb = mod._KB_ID
            mod._KB_DOCS_BUCKET = "test-bucket"
            mod._KB_ID = ""  # skip sync
            try:
                result = mod.upload_document.__wrapped__(
                    filename="doc.pdf",
                    content_base64=encoded,
                    content_type="application/pdf",
                )
            finally:
                mod._KB_DOCS_BUCKET = orig_bucket
                mod._KB_ID = orig_kb

        assert result["bucket"] == "test-bucket"
        assert result["filename"] == "doc.pdf"
        assert result["sizeBytes"] == len(content)
        assert "key" in result
        assert result["key"].startswith("uploads/")
        assert result["key"].endswith("_doc.pdf")

    def test_upload_handles_s3_error(self):
        """Should return error when S3 put_object fails."""
        with patch("agents.knowledge_chat_agent.boto3") as mock_boto3:
            mock_s3 = MagicMock()
            mock_boto3.client.return_value = mock_s3
            mock_s3.put_object.side_effect = Exception("Access denied")

            from agents import knowledge_chat_agent as mod
            orig = mod._KB_DOCS_BUCKET
            mod._KB_DOCS_BUCKET = "test-bucket"
            try:
                result = mod.upload_document.__wrapped__(
                    filename="doc.txt",
                    content_base64=base64.b64encode(b"data").decode(),
                )
            finally:
                mod._KB_DOCS_BUCKET = orig

        assert "error" in result
        assert "Access denied" in result["error"]


# ---------------------------------------------------------------------------
# _trigger_kb_sync tests
# ---------------------------------------------------------------------------
class TestTriggerKbSync:
    """Tests for the KB sync trigger helper."""

    def test_skips_when_no_kb_id(self):
        """Should skip sync when KNOWLEDGE_BASE_ID is not set."""
        from agents import knowledge_chat_agent as mod
        original = mod._KB_ID
        mod._KB_ID = ""
        try:
            with patch.dict(
                "os.environ", {"KNOWLEDGE_BASE_ID": ""}, clear=False
            ):
                result = _trigger_kb_sync()
        finally:
            mod._KB_ID = original

        assert "skipped" in result

    def test_starts_ingestion_job(self):
        """Should call start_ingestion_job when KB is configured."""
        with patch("agents.knowledge_chat_agent.boto3") as mock_boto3:
            mock_client = MagicMock()
            mock_boto3.client.return_value = mock_client
            mock_client.list_data_sources.return_value = {
                "dataSourceSummaries": [{"dataSourceId": "ds-001"}]
            }

            from agents import knowledge_chat_agent as mod
            original = mod._KB_ID
            mod._KB_ID = "kb-123"
            try:
                result = _trigger_kb_sync()
            finally:
                mod._KB_ID = original

        assert result == "ingestion_started"
        mock_client.start_ingestion_job.assert_called_once_with(
            knowledgeBaseId="kb-123", dataSourceId="ds-001"
        )


# ---------------------------------------------------------------------------
# Agent factory tests (Req 3.1, 3.2, 3.8, 3.9)
# ---------------------------------------------------------------------------
class TestCreateKnowledgeChatAgent:
    """Tests for the agent factory function."""

    @patch("agents.knowledge_chat_agent.BedrockModel")
    def test_creates_agent_with_claude_sonnet_4(self, mock_bedrock_model_cls):
        """Req 3.1: Should use Claude Sonnet 4 model."""
        mock_bedrock_model_cls.return_value = MagicMock()
        agent = create_knowledge_chat_agent()

        call_kwargs = mock_bedrock_model_cls.call_args[1]
        assert "claude-sonnet-4" in call_kwargs["model_id"]
        assert call_kwargs["region_name"] == "us-east-1"

    @patch("agents.knowledge_chat_agent.BedrockModel")
    def test_agent_has_both_tools(self, mock_bedrock_model_cls):
        """Req 3.3, 3.4: Should include search_knowledge_base and upload_document tools."""
        mock_bedrock_model_cls.return_value = MagicMock()
        agent = create_knowledge_chat_agent()

        registry = agent.tool_registry
        registered_names = set(registry.registry.keys())
        assert "search_knowledge_base" in registered_names
        assert "upload_document" in registered_names

    @patch("agents.knowledge_chat_agent.BedrockModel")
    def test_creates_agent_with_guardrail(self, mock_bedrock_model_cls):
        """Req 3.8: Should configure guardrail when guardrail_id is provided."""
        mock_bedrock_model_cls.return_value = MagicMock()
        agent = create_knowledge_chat_agent(
            guardrail_id="gr-abc123",
            guardrail_version="1",
        )

        call_kwargs = mock_bedrock_model_cls.call_args[1]
        assert call_kwargs["guardrail_id"] == "gr-abc123"
        assert call_kwargs["guardrail_version"] == "1"

    @patch("agents.knowledge_chat_agent.BedrockModel")
    def test_creates_agent_without_guardrail(self, mock_bedrock_model_cls):
        """Should not set guardrail when guardrail_id is None."""
        mock_bedrock_model_cls.return_value = MagicMock()
        agent = create_knowledge_chat_agent()

        call_kwargs = mock_bedrock_model_cls.call_args[1]
        assert "guardrail_id" not in call_kwargs

    @patch("agents.knowledge_chat_agent.BedrockModel")
    def test_guardrail_defaults_to_draft_version(self, mock_bedrock_model_cls):
        """Should default guardrail_version to DRAFT."""
        mock_bedrock_model_cls.return_value = MagicMock()
        create_knowledge_chat_agent(guardrail_id="gr-123")

        call_kwargs = mock_bedrock_model_cls.call_args[1]
        assert call_kwargs["guardrail_version"] == "DRAFT"

    @patch("agents.knowledge_chat_agent.BedrockModel")
    def test_system_prompt_is_set(self, mock_bedrock_model_cls):
        """Req 3.2: Agent should have a system prompt for knowledge assistant."""
        mock_bedrock_model_cls.return_value = MagicMock()
        agent = create_knowledge_chat_agent()
        assert agent.system_prompt == SYSTEM_PROMPT


# ---------------------------------------------------------------------------
# update_guardrail tests (Req 3.9)
# ---------------------------------------------------------------------------
class TestUpdateGuardrail:
    """Tests for dynamic guardrail switching."""

    def test_update_guardrail_sets_id_and_version(self):
        """Req 3.9: Should call update_config with guardrail params."""
        mock_agent = MagicMock()
        update_guardrail(mock_agent, guardrail_id="gr-new", guardrail_version="2")

        mock_agent.model.update_config.assert_called_once_with(
            guardrail_id="gr-new", guardrail_version="2"
        )

    def test_update_guardrail_defaults_version_to_draft(self):
        """Should default version to DRAFT when not specified."""
        mock_agent = MagicMock()
        update_guardrail(mock_agent, guardrail_id="gr-new")

        mock_agent.model.update_config.assert_called_once_with(
            guardrail_id="gr-new", guardrail_version="DRAFT"
        )

    def test_clear_guardrail(self):
        """Should clear guardrail when guardrail_id is None."""
        mock_agent = MagicMock()
        update_guardrail(mock_agent, guardrail_id=None)

        mock_agent.model.update_config.assert_called_once_with(
            guardrail_id=None, guardrail_version=None
        )
