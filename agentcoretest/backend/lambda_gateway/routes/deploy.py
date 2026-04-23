"""Deploy API route handler.

POST /api/deploy — deploy a new Agent (triggered by Agent Builder).

Requirements: 5.5, 5.6
Full implementation in task 6.5.
"""

import json
import logging

from backend.lambda_gateway.handler import AppError

logger = logging.getLogger(__name__)


def handle_post_deploy(event: dict, path: str) -> dict:
    """POST /api/deploy."""
    # TODO: task 6.5
    raise AppError(501, "NOT_IMPLEMENTED", "Deploy not yet implemented")
