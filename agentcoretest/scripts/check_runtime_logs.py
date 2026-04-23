"""Check CloudWatch logs for the ecommerce agent runtime."""

import boto3
import time

REGION = "us-east-1"
RUNTIME_ID = "ecommerce_order_agent-TAaUBxHAHk"

logs_client = boto3.client("logs", region_name=REGION)

# Try common log group patterns for AgentCore Runtime
LOG_GROUP_PATTERNS = [
    f"/aws/bedrock-agentcore/runtime/{RUNTIME_ID}",
    f"/aws/bedrock-agentcore/{RUNTIME_ID}",
    "/aws/bedrock-agentcore/runtime",
    "/aws/bedrock-agentcore",
]


def find_log_groups():
    """Search for relevant log groups."""
    print("Searching for log groups...")
    resp = logs_client.describe_log_groups(
        logGroupNamePrefix="/aws/bedrock-agentcore"
    )
    groups = resp.get("logGroups", [])
    if not groups:
        # Try broader search
        resp = logs_client.describe_log_groups(
            logGroupNamePrefix="/aws/bedrock"
        )
        groups = resp.get("logGroups", [])

    if not groups:
        resp = logs_client.describe_log_groups(limit=50)
        groups = [
            g for g in resp.get("logGroups", [])
            if "agentcore" in g["logGroupName"].lower()
            or "ecommerce" in g["logGroupName"].lower()
        ]

    for g in groups:
        print(f"  {g['logGroupName']}")
    return groups


def get_recent_logs(log_group_name, limit=50):
    """Get recent log events from a log group."""
    print(f"\nLogs from: {log_group_name}")
    try:
        # Get recent streams
        streams = logs_client.describe_log_streams(
            logGroupName=log_group_name,
            orderBy="LastEventTime",
            descending=True,
            limit=5,
        )
        for stream in streams.get("logStreams", []):
            stream_name = stream["logStreamName"]
            if "ecommerce" not in stream_name.lower():
                continue
            print(f"  Stream: {stream_name}")
            events = logs_client.get_log_events(
                logGroupName=log_group_name,
                logStreamName=stream_name,
                limit=limit,
                startFromHead=False,
            )
            for event in events.get("events", []):
                ts = event.get("timestamp", 0)
                msg = event.get("message", "")
                print(f"    [{ts}] {msg[:200]}")
    except Exception as e:
        print(f"  Error: {e}")


if __name__ == "__main__":
    groups = find_log_groups()
    if groups:
        for g in groups[:3]:
            get_recent_logs(g["logGroupName"])
    else:
        print("No AgentCore log groups found")
