"""Tests for Lambda Gateway handler — routing, RBAC, error handling.

Validates:
  - Req 9.6: RBAC enforcement (admin-only routes return 403 for non-admin users)
  - Req 2.3: Route dispatch to correct handlers
  - Unified error handling (AppError, unexpected errors)
"""

import json
import pytest

# We need to mock the route module imports before importing handler
from unittest.mock import patch, MagicMock

# Patch all route modules before handler import
_route_modules = [
    "backend.lambda_gateway.routes.agents",
    "backend.lambda_gateway.routes.chat",
    "backend.lambda_gateway.routes.memory",
    "backend.lambda_gateway.routes.policy",
    "backend.lambda_gateway.routes.eval",
    "backend.lambda_gateway.routes.monitor",
    "backend.lambda_gateway.routes.guardrail",
    "backend.lambda_gateway.routes.deploy",
]


@pytest.fixture(autouse=True)
def _reset_handler(monkeypatch):
    """Ensure handler module is freshly importable for each test."""
    import sys
    # Remove cached modules so handler re-imports cleanly
    for mod in list(sys.modules):
        if mod.startswith("backend.lambda_gateway"):
            del sys.modules[mod]


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_event(method: str, path: str, body: dict | None = None,
                groups: str = "", username: str = "testuser") -> dict:
    """Build a minimal API Gateway proxy event."""
    event = {
        "httpMethod": method,
        "path": path,
        "requestContext": {
            "authorizer": {
                "claims": {
                    "cognito:groups": groups,
                    "cognito:username": username,
                }
            }
        },
    }
    if body is not None:
        event["body"] = json.dumps(body)
    return event


def _parse_body(response: dict) -> dict:
    return json.loads(response["body"])


# ---------------------------------------------------------------------------
# RBAC tests (Req 9.6)
# ---------------------------------------------------------------------------

class TestRBAC:
    """Admin-only routes must return 403 for non-admin users."""

    ADMIN_ROUTES = [
        ("POST", "/api/policy"),
        ("GET", "/api/policy"),
        ("DELETE", "/api/policy/some-id"),
        ("POST", "/api/policy/generate"),
        ("POST", "/api/eval/config"),
        ("POST", "/api/eval/run"),
        ("GET", "/api/eval/results"),
        ("GET", "/api/monitor/metrics"),
        ("GET", "/api/monitor/logs"),
        ("POST", "/api/guardrail"),
        ("GET", "/api/guardrail"),
        ("PUT", "/api/guardrail/session-binding"),
    ]

    @pytest.mark.parametrize("method,path", ADMIN_ROUTES)
    def test_non_admin_gets_403(self, method, path):
        """Non-admin user accessing admin route should get 403."""
        from backend.lambda_gateway.handler import handler

        event = _make_event(method, path, groups="user")
        resp = handler(event, None)
        assert resp["statusCode"] == 403
        body = _parse_body(resp)
        assert body["errorCode"] == "FORBIDDEN"

    @pytest.mark.parametrize("method,path", ADMIN_ROUTES)
    def test_no_groups_gets_403(self, method, path):
        """User with no groups accessing admin route should get 403."""
        from backend.lambda_gateway.handler import handler

        event = _make_event(method, path, groups="")
        resp = handler(event, None)
        assert resp["statusCode"] == 403

    def test_admin_user_passes_rbac(self):
        """Admin user should pass RBAC check (route may return 200 or 501)."""
        from backend.lambda_gateway.handler import handler

        event = _make_event("GET", "/api/policy", groups="admin")
        resp = handler(event, None)
        # Should NOT be 403 — admin is allowed
        assert resp["statusCode"] != 403

    def test_non_admin_routes_accessible(self):
        """Non-admin routes should be accessible by any user."""
        from backend.lambda_gateway.handler import handler

        event = _make_event("GET", "/api/agents", groups="user")
        # This will fail because DynamoDB isn't available, but it should NOT be 403
        resp = handler(event, None)
        assert resp["statusCode"] != 403


# ---------------------------------------------------------------------------
# Routing tests
# ---------------------------------------------------------------------------

class TestRouting:
    """Verify route dispatch works correctly."""

    def test_options_returns_200(self):
        """CORS preflight should return 200."""
        from backend.lambda_gateway.handler import handler

        event = _make_event("OPTIONS", "/api/anything")
        resp = handler(event, None)
        assert resp["statusCode"] == 200

    def test_unknown_route_returns_404(self):
        """Unknown route should return 404."""
        from backend.lambda_gateway.handler import handler

        event = _make_event("GET", "/api/nonexistent", groups="admin")
        resp = handler(event, None)
        assert resp["statusCode"] == 404
        body = _parse_body(resp)
        assert body["errorCode"] == "NOT_FOUND"

    def test_wrong_method_returns_404(self):
        """Wrong HTTP method for a known path should return 404."""
        from backend.lambda_gateway.handler import handler

        # /api/agents only supports GET
        event = _make_event("DELETE", "/api/agents", groups="admin")
        resp = handler(event, None)
        assert resp["statusCode"] == 404


# ---------------------------------------------------------------------------
# Error handling tests
# ---------------------------------------------------------------------------

class TestErrorHandling:
    """Verify unified error handling."""

    def test_app_error_returns_correct_status(self):
        """AppError should produce the correct HTTP status and error code."""
        from backend.lambda_gateway.handler import AppError, _build_response, error_handler

        @error_handler
        def failing_handler(event, context):
            raise AppError(422, "VALIDATION_ERROR", "Bad input")

        resp = failing_handler({}, None)
        assert resp["statusCode"] == 422
        body = _parse_body(resp)
        assert body["errorCode"] == "VALIDATION_ERROR"
        assert body["message"] == "Bad input"

    def test_unexpected_error_returns_500(self):
        """Unexpected exceptions should return 500."""
        from backend.lambda_gateway.handler import error_handler

        @error_handler
        def crashing_handler(event, context):
            raise RuntimeError("boom")

        resp = crashing_handler({}, None)
        assert resp["statusCode"] == 500
        body = _parse_body(resp)
        assert body["errorCode"] == "INTERNAL_ERROR"

    def test_response_has_cors_headers(self):
        """All responses should include CORS headers."""
        from backend.lambda_gateway.handler import _build_response

        resp = _build_response(200, {"ok": True})
        assert resp["headers"]["Access-Control-Allow-Origin"] == "*"
        assert "Content-Type" in resp["headers"]


# ---------------------------------------------------------------------------
# Cognito helpers tests
# ---------------------------------------------------------------------------

class TestCognitoHelpers:
    """Test Cognito claim extraction."""

    def test_extract_groups_single(self):
        from backend.lambda_gateway.handler import extract_cognito_groups

        event = _make_event("GET", "/", groups="admin")
        groups = extract_cognito_groups(event)
        assert groups == ["admin"]

    def test_extract_groups_multiple(self):
        from backend.lambda_gateway.handler import extract_cognito_groups

        event = _make_event("GET", "/", groups="admin, user")
        groups = extract_cognito_groups(event)
        assert "admin" in groups
        assert "user" in groups

    def test_extract_groups_empty(self):
        from backend.lambda_gateway.handler import extract_cognito_groups

        event = {"requestContext": {"authorizer": {"claims": {}}}}
        groups = extract_cognito_groups(event)
        assert groups == []

    def test_extract_groups_missing_context(self):
        from backend.lambda_gateway.handler import extract_cognito_groups

        groups = extract_cognito_groups({})
        assert groups == []

    def test_extract_username(self):
        from backend.lambda_gateway.handler import extract_username

        event = _make_event("GET", "/", username="alice")
        assert extract_username(event) == "alice"

    def test_extract_username_fallback(self):
        from backend.lambda_gateway.handler import extract_username

        assert extract_username({}) == "anonymous"
