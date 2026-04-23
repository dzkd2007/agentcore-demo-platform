"""Check the very latest CloudWatch logs for MCP debug info."""

import boto3
import time

REGION = "us-east-1"
LOG_GROUP = "/aws/bedrock-agentcore/runtimes/<ECOMMERCE_RUNTIME_ID>-DEFAULT"
logs = boto3.client("logs", region_name=REGION)

# Get the most recent stream
streams = logs.describe_log_streams(
    logGroupName=LOG_GROUP,
    orderBy="LastEventTime",
    descending=True,
    limit=1,
)
stream = streams["logStreams"][0]
print(f"Latest stream: {stream['logStreamName']}")
print(f"Last event: {stream.get('lastEventTimestamp', '?')}")

# Get ALL events from this stream
events = logs.get_log_events(
    logGroupName=LOG_GROUP,
    logStreamName=stream["logStreamName"],
    startFromHead=True,
    limit=100,
)
print(f"\nAll {len(events['events'])} events:")
for e in events["events"]:
    ts = e["timestamp"]
    msg = e["message"].strip()
    # Show full message for our debug logs
    if any(k in msg for k in ["Loading gateway", "OAuth", "Gateway", "FAILED", "Initializing", "Agent ready", "tools"]):
        print(f"  [{ts}] >>> {msg}")
    else:
        print(f"  [{ts}] {msg[:150]}")
