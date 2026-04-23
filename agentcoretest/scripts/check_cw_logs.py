"""Check CloudWatch logs for ecommerce agent runtime."""

import boto3

REGION = "us-east-1"
RUNTIME_ID = "ecommerce_order_agent-TAaUBxHAHk"

logs = boto3.client("logs", region_name=REGION)

# Try the documented pattern
patterns = [
    f"/aws/bedrock-agentcore/runtimes/{RUNTIME_ID}-DEFAULT",
    f"/aws/bedrock-agentcore/runtimes/{RUNTIME_ID}-ecommerce_order_agent_endpoint",
    f"/aws/bedrock-agentcore/runtimes/{RUNTIME_ID}",
]

# Also search broadly
print("All agentcore log groups:")
try:
    resp = logs.describe_log_groups(
        logGroupNamePrefix="/aws/bedrock-agentcore"
    )
    for g in resp.get("logGroups", []):
        print(f"  {g['logGroupName']}")
except Exception as e:
    print(f"  Error: {e}")

print()
for pattern in patterns:
    print(f"Trying: {pattern}")
    try:
        streams = logs.describe_log_streams(
            logGroupName=pattern,
            orderBy="LastEventTime",
            descending=True,
            limit=3,
        )
        for s in streams.get("logStreams", []):
            print(f"  Stream: {s['logStreamName']}")
            events = logs.get_log_events(
                logGroupName=pattern,
                logStreamName=s["logStreamName"],
                limit=20,
                startFromHead=False,
            )
            for e in events.get("events", []):
                msg = e["message"][:200]
                print(f"    {msg}")
    except logs.exceptions.ResourceNotFoundException:
        print("  Not found")
    except Exception as e:
        print(f"  Error: {e}")
    print()
