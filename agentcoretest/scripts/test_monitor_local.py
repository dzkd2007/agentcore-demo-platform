"""Test monitor metrics and logs locally — calls AWS APIs directly.

Run: cd agentcoretest && uv run python scripts/test_monitor_local.py
"""

import boto3
import json
from datetime import datetime, timedelta, timezone

REGION = "us-east-1"
REGISTRY_TABLE = "agentcoredemodata-agent-registry"
CW_NAMESPACE = "AWS/Bedrock-AgentCore"
LOG_PREFIX = "/aws/bedrock-agentcore/runtimes/"

print("=== Monitor Local Test ===\n")

# 1. Get agents from registry
print("--- Step 1: Agent Registry ---")
ddb = boto3.resource("dynamodb", region_name=REGION)
table = ddb.Table(REGISTRY_TABLE)
resp = table.scan(
    FilterExpression=boto3.dynamodb.conditions.Attr("status").eq("active"),
    ProjectionExpression="agent_id, #n, endpoint",
    ExpressionAttributeNames={"#n": "name"},
)
agents = resp.get("Items", [])
print(f"  Active agents: {len(agents)}")
for a in agents:
    print(f"    {a['name']}: endpoint={a.get('endpoint', 'NONE')[:60]}...")

# 2. Test metrics for each agent
print("\n--- Step 2: CloudWatch Metrics ---")
cw = boto3.client("cloudwatch", region_name=REGION)
now = datetime.now(timezone.utc)
start = now - timedelta(hours=24)

for a in agents:
    endpoint = a.get("endpoint", "")
    if not endpoint:
        print(f"  {a['name']}: NO ENDPOINT — skipping")
        continue

    full_runtime = endpoint.split("/")[-1] if "/" in endpoint else endpoint
    # Strip -<10char_hash> suffix to get base name
    segments = full_runtime.rsplit("-", 1)
    if len(segments) == 2 and len(segments[1]) == 10:
        runtime_name = segments[0]
    else:
        runtime_name = full_runtime
    dims = [
        {"Name": "Resource", "Value": endpoint},
        {"Name": "Operation", "Value": "InvokeAgentRuntime"},
        {"Name": "Name", "Value": f"{runtime_name}::DEFAULT"},
    ]
    print(f"  {a['name']}: dims Resource={endpoint[-40:]}, Name={runtime_name}::DEFAULT")

    try:
        resp = cw.get_metric_statistics(
            Namespace=CW_NAMESPACE, MetricName="Invocations",
            Dimensions=dims, StartTime=start, EndTime=now,
            Period=3600, Statistics=["Sum"],
        )
        dps = resp.get("Datapoints", [])
        total = sum(d.get("Sum", 0) for d in dps)
        print(f"    Invocations={int(total)} (24h, {len(dps)} datapoints)")
        for dp in sorted(dps, key=lambda d: d["Timestamp"]):
            print(f"      {dp['Timestamp']}: Sum={dp['Sum']}")
    except Exception as e:
        print(f"    Invocations ERROR: {e}")

    try:
        resp = cw.get_metric_statistics(
            Namespace=CW_NAMESPACE, MetricName="Latency",
            Dimensions=dims, StartTime=start, EndTime=now,
            Period=3600, Statistics=["Average"],
        )
        dps = resp.get("Datapoints", [])
        avg = sum(d.get("Average", 0) for d in dps) / len(dps) if dps else 0
        print(f"    Latency={round(avg, 1)}ms ({len(dps)} datapoints)")
    except Exception:
        print(f"    Latency=N/A")

    try:
        resp = cw.get_metric_statistics(
            Namespace=CW_NAMESPACE, MetricName="Errors",
            Dimensions=dims, StartTime=start, EndTime=now,
            Period=3600, Statistics=["Sum"],
        )
        dps = resp.get("Datapoints", [])
        total = sum(d.get("Sum", 0) for d in dps)
        print(f"    Errors={int(total)}")
    except Exception:
        print(f"    Errors=N/A")

# 3. Test log groups discovery
print("\n--- Step 3: Log Groups ---")
logs = boto3.client("logs", region_name=REGION)
try:
    resp = logs.describe_log_groups(logGroupNamePrefix=LOG_PREFIX)
    groups = [g["logGroupName"] for g in resp.get("logGroups", [])]
    print(f"  Found {len(groups)} log groups:")
    for g in groups:
        print(f"    {g}")
except Exception as e:
    print(f"  ERROR: {e}")
    groups = []

# 4. Test log query
if groups:
    print("\n--- Step 4: Log Query (last 1h) ---")
    query_start = now - timedelta(hours=1)
    try:
        start_resp = logs.start_query(
            logGroupNames=groups,
            startTime=int(query_start.timestamp()),
            endTime=int(now.timestamp()),
            queryString="fields @timestamp, @message, @logStream | sort @timestamp desc | limit 5",
            limit=5,
        )
        import time
        for _ in range(10):
            time.sleep(0.5)
            result = logs.get_query_results(queryId=start_resp["queryId"])
            if result.get("status") in ("Complete", "Failed", "Cancelled"):
                break

        results = result.get("results", [])
        print(f"  Got {len(results)} log entries")
        for row in results[:3]:
            fields = {f["field"]: f["value"] for f in row}
            ts = fields.get("@timestamp", "")
            msg = fields.get("@message", "")[:80]
            print(f"    [{ts}] {msg}...")
    except Exception as e:
        print(f"  ERROR: {e}")

print("\n=== Done ===")
