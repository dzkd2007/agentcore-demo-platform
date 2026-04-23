"""Lambda Gateway — unified entry point and route dispatcher.

Handles all API requests from API Gateway, performs Cognito RBAC checks,
and dispatches to the appropriate route handler.

Requirements:
  2.3: Lambda Gateway forwards chat messages via A2A protocol
  9.6: Verify admin group membership for admin-only routes, return 403 otherwise
"""

import json
import logging
import traceback

logger = logging.getLogger(__name__)
logger.setLevel(logging.INFO)


# ---------------------------------------------------------------------------
# Error handling (Req 9.6 — unified error responses)
# ---------------------------------------------------------------------------

class AppError(Exception):
    """Application-level error with HTTP status code."""

    def __init__(self, status_code: int, error_code: str, message: str):
        super().__init__(message)
        self.status_code = status_code
        self.error_code = error_code
        self.message = message


def _build_response(status_code: int, body: dict) -> dict:
    """Build an API Gateway proxy response."""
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


def error_handler(func):
    """Decorator that catches exceptions and returns proper HTTP responses."""

    def wrapper(event, context):
        try:
            return func(event, context)
        except AppError as exc:
            logger.warning("AppError %s: %s", exc.error_code, exc.message)
            return _build_response(exc.status_code, {
                "errorCode": exc.error_code,
                "message": exc.message,
            })
        except Exception:
            logger.error("Unexpected error:\n%s", traceback.format_exc())
            return _build_response(500, {
                "errorCode": "INTERNAL_ERROR",
                "message": "服务器内部错误",
            })

    return wrapper


# ---------------------------------------------------------------------------
# Cognito helpers
# ---------------------------------------------------------------------------

def extract_cognito_groups(event: dict) -> list[str]:
    """Extract Cognito user groups from the API Gateway authorizer claims."""
    try:
        claims = (
            event.get("requestContext", {})
            .get("authorizer", {})
            .get("claims", {})
        )
        groups_str = claims.get("cognito:groups", "")
        if not groups_str:
            return []
        # Cognito encodes multiple groups as a comma-separated string
        return [g.strip() for g in groups_str.split(",") if g.strip()]
    except Exception:
        return []


def extract_username(event: dict) -> str:
    """Extract the authenticated username from Cognito claims."""
    try:
        claims = (
            event.get("requestContext", {})
            .get("authorizer", {})
            .get("claims", {})
        )
        return claims.get("cognito:username", claims.get("sub", "anonymous"))
    except Exception:
        return "anonymous"


# ---------------------------------------------------------------------------
# RBAC configuration
# ---------------------------------------------------------------------------

# Routes that require admin group membership (Req 9.6)
ADMIN_ONLY_PREFIXES = (
    "/api/policy",
    "/api/eval",
    "/api/monitor",
    "/api/guardrail",
)


def _is_admin_route(path: str) -> bool:
    """Return True if the path requires admin privileges."""
    return any(path.startswith(prefix) for prefix in ADMIN_ONLY_PREFIXES)


# ---------------------------------------------------------------------------
# Route imports (lazy — each module lives alongside this handler)
# ---------------------------------------------------------------------------

from backend.lambda_gateway.routes import agents as _agents_route  # noqa: E402
from backend.lambda_gateway.routes import chat as _chat_route  # noqa: E402
from backend.lambda_gateway.routes import memory as _memory_route  # noqa: E402
from backend.lambda_gateway.routes import policy as _policy_route  # noqa: E402
from backend.lambda_gateway.routes import eval as _eval_route  # noqa: E402
from backend.lambda_gateway.routes import monitor as _monitor_route  # noqa: E402
from backend.lambda_gateway.routes import guardrail as _guardrail_route  # noqa: E402
from backend.lambda_gateway.routes import deploy as _deploy_route  # noqa: E402


# ---------------------------------------------------------------------------
# Router
# ---------------------------------------------------------------------------

class _Router:
    """Simple path-prefix router."""

    def __init__(self):
        self._routes: list[tuple[str, str, callable]] = []

    def add(self, method: str, prefix: str, handler_fn: callable):
        self._routes.append((method.upper(), prefix, handler_fn))

    def dispatch(self, method: str, path: str, event: dict) -> dict:
        method = method.upper()
        for route_method, prefix, handler_fn in self._routes:
            if method == route_method and path.startswith(prefix):
                return handler_fn(event, path)
        raise AppError(404, "NOT_FOUND", f"Route not found: {method} {path}")


router = _Router()

# Register routes
router.add("GET", "/api/agents", _agents_route.handle_get_agents)
router.add("POST", "/api/chat", _chat_route.handle_post_chat)
router.add("GET", "/api/memory", _memory_route.handle_get_memory)
router.add("DELETE", "/api/memory", _memory_route.handle_delete_memory)
router.add("POST", "/api/policy/generate", _policy_route.handle_post_policy_generate)
router.add("POST", "/api/policy", _policy_route.handle_post_policy)
router.add("GET", "/api/policy", _policy_route.handle_get_policy)
router.add("DELETE", "/api/policy", _policy_route.handle_delete_policy)
router.add("POST", "/api/eval/config", _eval_route.handle_post_eval_config)
router.add("POST", "/api/eval/run", _eval_route.handle_post_eval_run)
router.add("GET", "/api/eval/results", _eval_route.handle_get_eval_results)
router.add("GET", "/api/monitor/metrics", _monitor_route.handle_get_metrics)
router.add("GET", "/api/monitor/traces/detail", _monitor_route.handle_get_trace_detail)
router.add("GET", "/api/monitor/traces", _monitor_route.handle_get_traces)
router.add("GET", "/api/monitor/logs", _monitor_route.handle_get_logs)
router.add("POST", "/api/guardrail", _guardrail_route.handle_post_guardrail)
router.add("GET", "/api/guardrail", _guardrail_route.handle_get_guardrail)
router.add("PUT", "/api/guardrail/session-binding", _guardrail_route.handle_put_session_binding)
router.add("POST", "/api/deploy", _deploy_route.handle_post_deploy)


# ---------------------------------------------------------------------------
# Lambda entry point
# ---------------------------------------------------------------------------

@error_handler
def handler(event, context):
    """Lambda handler — unified API entry point."""
    http_method = event.get("httpMethod", "GET")
    path = event.get("path", "")

    # CORS preflight
    if http_method == "OPTIONS":
        return _build_response(200, {"message": "OK"})

    # RBAC check (Req 9.6)
    if _is_admin_route(path):
        groups = extract_cognito_groups(event)
        if "admin" not in groups:
            raise AppError(403, "FORBIDDEN", "权限不足：需要 admin 权限")

    return router.dispatch(http_method, path, event)
