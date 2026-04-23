"""Monitor API route handlers (admin-only).

GET /api/monitor/metrics — CloudWatch agent metrics
GET /api/monitor/logs    — CloudWatch logs

Requirements: 8.2, 8.4, 8.6
"""

import json
import logging
import os
import time
from datetime import datetime, timedelta, timezone

import boto3

from backend.lambda_gateway.handler import AppError

logger = logging.getLogger(__name__)

_REGION = os.environ.get("AWS_REGION", "us-east-1")
_AGENT_REGISTRY_TABLE = os.environ.get(
    "AGENT_REGISTRY_TABLE_NAME", "agentcore-demo-agent-registry"
)

# AgentCore publishes metrics under this namespace
_CW_NAMESPACE = "AWS/Bedrock-AgentCore"

# Log group prefix for AgentCore Runtime
_LOG_GROUP_PREFIX = "/aws/bedrock-agentcore/runtimes/"

_TIME_RANGES = {
    "15min": 15, "30min": 30, "1h": 60, "6h": 360, "24h": 1440,
}


def _ok(body: dict) -> dict:
    return {
        "statusCode": 200,
        "headers": {"Content-Type": "application/json", "Access-Control-Allow-Origin": "*"},
        "body": json.dumps(body, ensure_ascii=False, default=str),
    }


def _parse_time_range(qs: dict):
    now = datetime.now(timezone.utc)
    minutes = _TIME_RANGES.get(qs.get("timeRange", "1h"), 60)
    return now - timedelta(minutes=minutes), now


def _get_agents():
    """Get active agents from registry with their endpoint ARNs."""
    try:
        table = boto3.resource("dynamodb", region_name=_REGION).Table(_AGENT_REGISTRY_TABLE)
        resp = table.scan(
            FilterExpression=boto3.dynamodb.conditions.Attr("status").eq("active"),
            ProjectionExpression="agent_id, #n, endpoint",
            ExpressionAttributeNames={"#n": "name"},
        )
        return resp.get("Items", [])
    except Exception as exc:
        logger.error("Failed to scan agent registry: %s", exc)
        return []


def _runtime_name_from_arn(arn: str) -> str:
    """Extract runtime name (without hash suffix) from ARN.

    ARN: arn:aws:bedrock-agentcore:...:runtime/<ECOMMERCE_RUNTIME_ID>
    Name dim: ecommerceagent_test (strip the -<hash> suffix)
    """
    parts = arn.split("/")
    full_name = parts[-1] if len(parts) > 1 else arn
    # Runtime names have format: name-<10char_hash>
    # Strip the last -<hash> part
    segments = full_name.rsplit("-", 1)
    if len(segments) == 2 and len(segments[1]) == 10:
        return segments[0]
    return full_name


def _get_metric(cw, metric_name, dims, start, end, stat="Sum"):
    try:
        # Use 1-hour period for reliable data, aggregate in code
        resp = cw.get_metric_statistics(
            Namespace=_CW_NAMESPACE,
            MetricName=metric_name,
            Dimensions=dims,
            StartTime=start, EndTime=end,
            Period=3600,
            Statistics=[stat],
        )
        dps = resp.get("Datapoints", [])
        if not dps:
            return 0.0
        if stat == "Sum":
            return sum(d.get("Sum", 0.0) for d in dps)
        elif stat == "Average":
            return sum(d.get("Average", 0.0) for d in dps) / len(dps)
        return 0.0
    except Exception:
        return 0.0


def handle_get_metrics(event: dict, path: str) -> dict:
    """GET /api/monitor/metrics — Agent invocation metrics from CloudWatch."""
    qs = event.get("queryStringParameters") or {}
    start, end = _parse_time_range(qs)
    cw = boto3.client("cloudwatch", region_name=_REGION)
    agents = _get_agents()

    metrics = []
    for agent in agents:
        agent_id = agent.get("agent_id", "")
        agent_name = agent.get("name", agent_id)
        endpoint = agent.get("endpoint", "")

        if not endpoint:
            metrics.append({
                "agentId": agent_id, "agentName": agent_name,
                "totalInvocations": 0, "inputTokens": 0, "outputTokens": 0,
                "avgLatencyMs": 0.0, "errorRate": 0.0,
            })
            continue

        runtime_name = _runtime_name_from_arn(endpoint)
        # Dimensions matching actual CloudWatch data:
        # Resource=<runtime ARN>, Operation=InvokeAgentRuntime, Name=<runtime>::DEFAULT
        dims = [
            {"Name": "Resource", "Value": endpoint},
            {"Name": "Operation", "Value": "InvokeAgentRuntime"},
            {"Name": "Name", "Value": f"{runtime_name}::DEFAULT"},
        ]
        logger.info("Querying metrics for %s: endpoint=%s, Name=%s::DEFAULT", agent_name, endpoint, runtime_name)

        invocations = _get_metric(cw, "Invocations", dims, start, end, "Sum")
        latency = _get_metric(cw, "Latency", dims, start, end, "Average")
        errors = _get_metric(cw, "Errors", dims, start, end, "Sum")
        error_rate = (errors / invocations * 100) if invocations > 0 else 0.0

        # Token metrics may use Bedrock namespace — try both
        input_tokens = _get_metric(cw, "TokenCount", dims, start, end, "Sum")

        metrics.append({
            "agentId": agent_id,
            "agentName": agent_name,
            "totalInvocations": int(invocations),
            "inputTokens": int(input_tokens),
            "outputTokens": 0,  # AgentCore doesn't split input/output tokens
            "avgLatencyMs": round(latency, 1),
            "errorRate": round(error_rate, 2),
        })

    return _ok({"metrics": metrics})


def handle_get_logs(event: dict, path: str) -> dict:
    """GET /api/monitor/logs — CloudWatch logs from AgentCore Runtime log groups."""
    qs = event.get("queryStringParameters") or {}
    start, end = _parse_time_range(qs)
    agent_filter = qs.get("agentId", "")
    session_filter = qs.get("sessionId", "")
    level_filter = qs.get("level", "")
    limit = min(int(qs.get("limit", "50")), 200)

    logs_client = boto3.client("logs", region_name=_REGION)

    # Discover log groups — include both runtime-specific and general
    try:
        resp = logs_client.describe_log_groups(logGroupNamePrefix=_LOG_GROUP_PREFIX)
        log_groups = [g["logGroupName"] for g in resp.get("logGroups", [])]
    except Exception as exc:
        logger.error("Failed to list log groups: %s", exc)
        return _ok({"logs": []})

    # Also check Lambda Gateway logs
    try:
        resp2 = logs_client.describe_log_groups(logGroupNamePrefix="/aws/lambda/agentcore-demo")
        log_groups.extend(g["logGroupName"] for g in resp2.get("logGroups", []))
    except Exception:
        pass

    if not log_groups:
        return _ok({"logs": []})

    # If agent filter, narrow to matching log groups
    if agent_filter:
        log_groups = [g for g in log_groups if agent_filter.lower() in g.lower()]
        if not log_groups:
            return _ok({"logs": []})

    # Build Insights query
    query_parts = ["fields @timestamp, @message, @logStream"]
    filters = []
    if session_filter:
        filters.append(f'@message like "{session_filter}"')
    if level_filter:
        filters.append(f'@message like "{level_filter}"')
    if filters:
        query_parts.append("| filter " + " and ".join(filters))
    query_parts.append("| sort @timestamp desc")
    query_parts.append(f"| limit {limit}")
    query_string = "\n".join(query_parts)

    try:
        start_resp = logs_client.start_query(
            logGroupNames=log_groups,
            startTime=int(start.timestamp()),
            endTime=int(end.timestamp()),
            queryString=query_string,
            limit=limit,
        )
        query_id = start_resp["queryId"]

        results = []
        for _ in range(15):
            time.sleep(0.5)
            result_resp = logs_client.get_query_results(queryId=query_id)
            if result_resp.get("status") in ("Complete", "Failed", "Cancelled"):
                results = result_resp.get("results", [])
                break
    except Exception as exc:
        logger.error("CloudWatch Logs query failed: %s", exc)
        results = []

    logs = []
    for row in results:
        fields = {f["field"]: f["value"] for f in row}
        message = fields.get("@message", "")
        timestamp = fields.get("@timestamp", "")
        log_stream = fields.get("@logStream", "")

        # Detect level
        detected_level = "INFO"
        msg_upper = message.upper()
        if "ERROR" in msg_upper:
            detected_level = "ERROR"
        elif "WARN" in msg_upper:
            detected_level = "WARN"

        # Extract agent name from log stream path
        # Format: 2026/04/15/[runtime-logs-sess-xxx]container-id
        agent_name = ""
        for lg in log_groups:
            if any(part in log_stream for part in lg.split("/")):
                agent_name = lg.replace(_LOG_GROUP_PREFIX, "").split("-")[0]
                break

        # Extract session from log stream name
        session_id = ""
        if "sess-" in log_stream:
            try:
                sess_start = log_stream.index("sess-")
                sess_end = log_stream.index("]", sess_start)
                session_id = log_stream[sess_start:sess_end]
            except ValueError:
                pass

        logs.append({
            "timestamp": timestamp,
            "agentId": agent_name,
            "sessionId": session_id,
            "level": detected_level,
            "message": message[:200],
            "fullContent": message,
        })

    return _ok({"logs": logs})


# ---------------------------------------------------------------------------
# Trace handlers — X-Ray trace data from AgentCore Observability
# ---------------------------------------------------------------------------

def handle_get_traces(event: dict, path: str) -> dict:
    """GET /api/monitor/traces — X-Ray trace summaries."""
    qs = event.get("queryStringParameters") or {}
    start, end = _parse_time_range(qs)
    session_filter = qs.get("sessionId", "")
    agent_filter = qs.get("agentId", "")
    limit = min(int(qs.get("limit", "50")), 100)

    xray = boto3.client("xray", region_name=_REGION)

    # X-Ray GetTraceSummaries has max 6h window — chunk if needed
    traces = []
    chunk_start = start
    while chunk_start < end and len(traces) < limit:
        chunk_end = min(chunk_start + timedelta(hours=6), end)
        try:
            kwargs = {
                "StartTime": chunk_start,
                "EndTime": chunk_end,
                "Sampling": False,
            }
            # Build filter expression
            filter_parts = []
            if session_filter:
                filter_parts.append(f'annotation.session_id = "{session_filter}"')
            if agent_filter:
                filter_parts.append(f'service("{agent_filter}")')
            if filter_parts:
                kwargs["FilterExpression"] = " AND ".join(filter_parts)

            resp = xray.get_trace_summaries(**kwargs)
            for t in resp.get("TraceSummaries", []):
                http_info = t.get("Http", {})
                entry_point = t.get("EntryPoint", {})
                service_ids = t.get("ServiceIds", [])

                # Extract service name from ServiceIds
                service_name = ""
                for sid in service_ids:
                    name = sid.get("Name", "")
                    if name and "xray" not in name.lower():
                        service_name = name
                        break

                traces.append({
                    "traceId": t.get("Id", ""),
                    "duration": round(t.get("Duration", 0), 3),
                    "timestamp": t.get("Id", "").split("-")[0] if "-" in t.get("Id", "") else "",
                    "responseTime": round(t.get("ResponseTime", 0), 3),
                    "hasError": t.get("HasError", False),
                    "hasFault": t.get("HasFault", False),
                    "hasThrottle": t.get("HasThrottle", False),
                    "httpStatus": http_info.get("HttpStatus", 0),
                    "httpMethod": http_info.get("HttpMethod", ""),
                    "httpUrl": http_info.get("HttpURL", ""),
                    "serviceName": service_name,
                    "startTime": str(t.get("Id", "")),
                    "annotations": {
                        k: v[0].get("AnnotationValue", {}).get("StringValue", str(v[0].get("AnnotationValue", {})))
                        for k, v in t.get("Annotations", {}).items()
                    } if t.get("Annotations") else {},
                })
            # Handle pagination
            while resp.get("NextToken"):
                resp = xray.get_trace_summaries(
                    **kwargs, NextToken=resp["NextToken"]
                )
                for t in resp.get("TraceSummaries", []):
                    http_info = t.get("Http", {})
                    service_ids = t.get("ServiceIds", [])
                    service_name = ""
                    for sid in service_ids:
                        name = sid.get("Name", "")
                        if name and "xray" not in name.lower():
                            service_name = name
                            break
                    traces.append({
                        "traceId": t.get("Id", ""),
                        "duration": round(t.get("Duration", 0), 3),
                        "timestamp": "",
                        "responseTime": round(t.get("ResponseTime", 0), 3),
                        "hasError": t.get("HasError", False),
                        "hasFault": t.get("HasFault", False),
                        "hasThrottle": t.get("HasThrottle", False),
                        "httpStatus": http_info.get("HttpStatus", 0),
                        "httpMethod": http_info.get("HttpMethod", ""),
                        "httpUrl": http_info.get("HttpURL", ""),
                        "serviceName": service_name,
                        "startTime": "",
                        "annotations": {},
                    })
                if len(traces) >= limit:
                    break
        except Exception as exc:
            logger.error("X-Ray GetTraceSummaries failed: %s", exc)
        chunk_start = chunk_end

    return _ok({"traces": traces[:limit]})


def handle_get_trace_detail(event: dict, path: str) -> dict:
    """GET /api/monitor/traces/{traceId} — Full trace with spans."""
    qs = event.get("queryStringParameters") or {}
    trace_id = qs.get("traceId", "")
    if not trace_id:
        # Try to extract from path: /api/monitor/traces/1-xxx-yyy
        parts = path.rstrip("/").split("/")
        if len(parts) >= 4:
            trace_id = parts[-1]

    if not trace_id:
        return _ok({"segments": [], "error": "traceId required"})

    xray = boto3.client("xray", region_name=_REGION)

    try:
        resp = xray.batch_get_traces(TraceIds=[trace_id])
        raw_traces = resp.get("Traces", [])
        if not raw_traces:
            return _ok({"segments": [], "traceId": trace_id})

        trace = raw_traces[0]
        segments = []
        for seg in trace.get("Segments", []):
            doc_str = seg.get("Document", "{}")
            try:
                doc = json.loads(doc_str)
            except Exception:
                doc = {}

            segment_data = {
                "id": seg.get("Id", doc.get("id", "")),
                "name": doc.get("name", ""),
                "startTime": doc.get("start_time", 0),
                "endTime": doc.get("end_time", 0),
                "duration": round(doc.get("end_time", 0) - doc.get("start_time", 0), 4),
                "error": doc.get("error", False),
                "fault": doc.get("fault", False),
                "throttle": doc.get("throttle", False),
                "http": doc.get("http", {}),
                "annotations": doc.get("annotations", {}),
                "metadata": doc.get("metadata", {}),
                "subsegments": [],
            }

            # Flatten subsegments recursively
            def _flatten_subsegments(subs, depth=0):
                result = []
                for sub in (subs or []):
                    result.append({
                        "id": sub.get("id", ""),
                        "name": sub.get("name", ""),
                        "startTime": sub.get("start_time", 0),
                        "endTime": sub.get("end_time", 0),
                        "duration": round(sub.get("end_time", 0) - sub.get("start_time", 0), 4),
                        "error": sub.get("error", False),
                        "fault": sub.get("fault", False),
                        "namespace": sub.get("namespace", ""),
                        "annotations": sub.get("annotations", {}),
                        "depth": depth,
                    })
                    result.extend(_flatten_subsegments(sub.get("subsegments"), depth + 1))
                return result

            segment_data["subsegments"] = _flatten_subsegments(doc.get("subsegments"))
            segments.append(segment_data)

        return _ok({"traceId": trace_id, "segments": segments})

    except Exception as exc:
        logger.error("X-Ray BatchGetTraces failed: %s", exc)
        return _ok({"segments": [], "traceId": trace_id, "error": str(exc)})
