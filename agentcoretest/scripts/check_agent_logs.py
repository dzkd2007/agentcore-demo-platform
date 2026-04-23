"""Check CloudWatch logs for the new ecommerceagent runtime."""

import boto3
import time

REGION = "us-east-1"
logs = boto3.client("logs", region_name=REGION)

# Search for log groups with ecommerceagent
print("Searching for ecommerceagent log groups...")
resp = logs.describe_log_groups(
    logGroupNamePrefix="/aws/bedrock-agentcore/runtimes/ecommerceagent"
)
for g in resp.get("logGroups", []):
    print(f"  {g['logGroupName']}")

# Also try broader search
resp2 = logs.describe_log_groups(
    logGroupNamePrefix="/aws/bedrock-agentcore"
)
for g in resp2.get("logGroups", []):
    name = g["logGroupName"]
    if "ecommerce" in name.lower() or "test" in name.lower():
        print(f"  Found: {name}")
        # Get recent logs
        try:
            streams = logs.describe_log_streams(
                logGroupName=name,
                orderBy="LastEventTime",
                descending=True,
                limit=3,
            )
            for s in streams.get("logStreams", []):
                sn = s["logStreamName"]
                print(f"    Stream: {sn}")
                events = logs.get_log_events(
                    logGroupName=name,
                    logStreamName=sn,
                    limit=30,
                    startFromHead=False,
                )
                for e in events.get("events", []):
                    msg = e["message"].strip()[:200]
                    print(f"      {msg}")
        except Exception as ex:
            print(f"    Error: {ex}")
