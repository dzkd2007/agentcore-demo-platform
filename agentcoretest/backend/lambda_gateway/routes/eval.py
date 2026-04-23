"""Eval API route handlers (admin-only).

POST /api/eval/config   — save Online Evaluation config
POST /api/eval/run      — run On-demand evaluation
GET  /api/eval/results  — get evaluation results

Requirements: 7.4, 7.5, 7.6, 7.7, 7.8
"""

import json
import logging
import os

import boto3

from backend.lambda_gateway.handler import AppError

logger = logging.getLogger(__name__)

_REGION = os.environ.get("AWS_REGION", "us-east-1")
_EVAL_AGENT_ID = os.environ.get("AGENTCORE_EVAL_AGENT_ID", "")


def _get_agentcore_client():
    """Return a boto3 client for AgentCore Evaluations operations."""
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
        "body": json.dumps(body, ensure_ascii=False, default=str),
    }


def handle_post_eval_config(event: dict, path: str) -> dict:
    """POST /api/eval/config — save Online Evaluation configuration (Req 7.4).

    Request body: {
        "enabled": true,
        "samplingRate": 0.1,
        "evaluators": ["correctness", "relevance", "safety"]
    }
    """
    body = json.loads(event.get("body") or "{}")
    enabled = body.get("enabled", False)
    sampling_rate = body.get("samplingRate", 0.01)
    evaluators = body.get("evaluators", [])

    if not isinstance(sampling_rate, (int, float)) or not (0 < sampling_rate <= 1.0):
        raise AppError(400, "VALIDATION_ERROR", "samplingRate must be between 0 and 1.0")
    if not isinstance(evaluators, list):
        raise AppError(400, "VALIDATION_ERROR", "evaluators must be a list")

    client = _get_agentcore_client()

    try:
        evaluator_configs = []
        for ev_name in evaluators:
            evaluator_configs.append({"evaluatorName": ev_name, "enabled": True})

        client.update_evaluation_config(
            agentId=_EVAL_AGENT_ID,
            onlineEvaluationConfig={
                "enabled": enabled,
                "samplingRate": sampling_rate,
                "evaluators": evaluator_configs,
            },
        )
    except Exception as exc:
        logger.error("update_evaluation_config failed: %s", exc)
        raise AppError(502, "EVAL_CONFIG_FAILED", f"Failed to save eval config: {exc}")

    return _response(200, {
        "message": "Evaluation config saved",
        "enabled": enabled,
        "samplingRate": sampling_rate,
        "evaluators": evaluators,
    })


def handle_post_eval_run(event: dict, path: str) -> dict:
    """POST /api/eval/run — run On-demand evaluation (Req 7.5).

    Request body: {
        "traceId": "..." or "sessionId": "...",
        "evaluators": ["correctness", "relevance"]
    }
    """
    body = json.loads(event.get("body") or "{}")
    trace_id = body.get("traceId", "").strip()
    session_id = body.get("sessionId", "").strip()
    evaluators = body.get("evaluators", [])

    if not trace_id and not session_id:
        raise AppError(400, "VALIDATION_ERROR", "traceId or sessionId is required")

    client = _get_agentcore_client()

    try:
        kwargs: dict = {
            "agentId": _EVAL_AGENT_ID,
            "evaluators": [{"evaluatorName": e} for e in evaluators],
        }
        if trace_id:
            kwargs["traceId"] = trace_id
        if session_id:
            kwargs["sessionId"] = session_id

        resp = client.run_evaluation(**kwargs)
    except Exception as exc:
        logger.error("run_evaluation failed: %s", exc)
        raise AppError(502, "EVAL_RUN_FAILED", f"Failed to run evaluation: {exc}")

    return _response(200, {
        "evaluationId": resp.get("evaluationId", ""),
        "status": resp.get("status", "RUNNING"),
        "message": "Evaluation started",
    })


def handle_get_eval_results(event: dict, path: str) -> dict:
    """GET /api/eval/results — get evaluation results (Req 7.6, 7.7, 7.8).

    Query params: evaluationId (optional), agentId (optional), limit (optional)
    """
    qs = event.get("queryStringParameters") or {}
    evaluation_id = qs.get("evaluationId", "")
    limit = int(qs.get("limit", "50"))

    client = _get_agentcore_client()

    try:
        kwargs: dict = {"agentId": _EVAL_AGENT_ID}
        if evaluation_id:
            kwargs["evaluationId"] = evaluation_id
        kwargs["maxResults"] = min(limit, 100)

        resp = client.get_evaluation_results(**kwargs)
    except Exception as exc:
        logger.error("get_evaluation_results failed: %s", exc)
        return _response(200, {"results": [], "scoreOverview": {}})

    # Parse raw results into frontend-friendly format
    raw_results = resp.get("results", [])
    results = []
    score_totals: dict[str, list[float]] = {}

    for r in raw_results:
        scores = r.get("scores", {})
        total_score = sum(scores.values()) / max(len(scores), 1)

        results.append({
            "sessionId": r.get("sessionId", ""),
            "traceId": r.get("traceId", ""),
            "timestamp": r.get("timestamp", ""),
            "scores": scores,
            "totalScore": round(total_score, 3),
            "details": r.get("details"),
        })

        # Accumulate for score overview
        for dim, score in scores.items():
            score_totals.setdefault(dim, []).append(score)

    # Build score overview cards (Req 7.6)
    score_overview = {}
    for dim, values in score_totals.items():
        avg = sum(values) / len(values)
        score_overview[dim] = {
            "average": round(avg, 3),
            "count": len(values),
        }

    return _response(200, {
        "results": results,
        "scoreOverview": score_overview,
    })
