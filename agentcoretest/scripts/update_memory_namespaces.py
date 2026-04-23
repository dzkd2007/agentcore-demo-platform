"""Update Memory strategies to use per-session namespace templates.

Run: cd agentcoretest && uv run python scripts/update_memory_namespaces.py
"""

import boto3
import json

MEMORY_ID = "<MEMORY_ID>"
REGION = "us-east-1"

client = boto3.client("bedrock-agentcore-control", region_name=REGION)

# First get current strategies to find their IDs
mem = client.get_memory(memoryId=MEMORY_ID)
strategies = mem["memory"]["strategies"]
print("Current strategies:")
for s in strategies:
    print(f"  {s['strategyId']}: {s['name']} type={s['type']} ns={s.get('namespaces', [])}")

# Build modify list — change namespaces to per-session templates
modify_list = []
for s in strategies:
    sid = s["strategyId"]
    stype = s["type"]
    if stype == "USER_PREFERENCE":
        new_ns = ["preference/{actorId}/{sessionId}"]
    elif stype == "SEMANTIC":
        new_ns = ["semantic/{actorId}/{sessionId}"]
    elif stype == "SUMMARIZATION":
        new_ns = ["summary/{actorId}/{sessionId}"]
    else:
        continue

    modify_list.append({
        "memoryStrategyId": sid,
        "namespaceTemplates": new_ns,
    })

print(f"\nModifying {len(modify_list)} strategies...")
for m in modify_list:
    print(f"  {m['memoryStrategyId']} -> {m['namespaceTemplates']}")

response = client.update_memory(
    memoryId=MEMORY_ID,
    memoryStrategies={
        "modifyMemoryStrategies": modify_list,
    },
)

print("\nUpdate submitted. Verifying...")

# Verify
mem2 = client.get_memory(memoryId=MEMORY_ID)
for s in mem2["memory"]["strategies"]:
    print(f"  {s['name']}: type={s['type']}, namespaces={s.get('namespaces', [])}, status={s['status']}")

print("Done.")
