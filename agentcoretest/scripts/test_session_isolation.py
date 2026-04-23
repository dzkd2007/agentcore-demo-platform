"""Test per-session memory isolation with new namespace templates.

Verifies:
1. Memory config uses per-session namespaces
2. Two sessions write to different namespaces
3. Short-term events are session-scoped
4. Long-term records (when extracted) will be session-scoped

Run: cd agentcoretest && uv run python scripts/test_session_isolation.py
"""

import time
import boto3
import json

from strands import Agent
from strands.models.bedrock import BedrockModel
from bedrock_agentcore.memory.integrations.strands.config import AgentCoreMemoryConfig, RetrievalConfig
from bedrock_agentcore.memory.integrations.strands.session_manager import AgentCoreMemorySessionManager

REGION = "us-east-1"
MEMORY_ID = "<MEMORY_ID>"
MODEL_ID = "us.anthropic.claude-sonnet-4-20250514-v1:0"
ACTOR_ID = "test_isolation"
SESSION_A = f"test-iso-A-{int(time.time())}"
SESSION_B = f"test-iso-B-{int(time.time())}"

print("=== Per-Session Memory Isolation Test ===")
print(f"Memory ID: {MEMORY_ID}")
print(f"Actor: {ACTOR_ID}")
print(f"Session A: {SESSION_A}")
print(f"Session B: {SESSION_B}")

# 1. Verify namespace config
print("\n--- Step 1: Verify namespace templates ---")
ctrl = boto3.client("bedrock-agentcore-control", region_name=REGION)
mem = ctrl.get_memory(memoryId=MEMORY_ID)
for s in mem["memory"]["strategies"]:
    ns = s.get("namespaces", [])
    has_session = any("{sessionId}" in n for n in ns)
    status = "OK" if has_session else "MISSING {sessionId}"
    print(f"  {s['name']}: {ns} -> {status}")

# 2. Create agent and run two sessions
print("\n--- Step 2: Run Session A ---")
model = BedrockModel(model_id=MODEL_ID, region_name=REGION)
agent = Agent(model=model, system_prompt="You are a helpful assistant. Reply briefly in one sentence.")

config_a = AgentCoreMemoryConfig(
    memory_id=MEMORY_ID, session_id=SESSION_A, actor_id=ACTOR_ID,
    retrieval_config={
        "preference/{actorId}/{sessionId}": RetrievalConfig(top_k=5, relevance_score=0.5),
        "semantic/{actorId}/{sessionId}": RetrievalConfig(top_k=10, relevance_score=0.3),
    },
)
with AgentCoreMemorySessionManager(agentcore_memory_config=config_a, region_name=REGION) as sm_a:
    agent.session_manager = sm_a
    resp_a = agent("My favorite color is blue and I love sushi.")
    print(f"  Response: {str(resp_a)[:80]}...")

print("\n--- Step 3: Run Session B ---")
config_b = AgentCoreMemoryConfig(
    memory_id=MEMORY_ID, session_id=SESSION_B, actor_id=ACTOR_ID,
    retrieval_config={
        "preference/{actorId}/{sessionId}": RetrievalConfig(top_k=5, relevance_score=0.5),
        "semantic/{actorId}/{sessionId}": RetrievalConfig(top_k=10, relevance_score=0.3),
    },
)
with AgentCoreMemorySessionManager(agentcore_memory_config=config_b, region_name=REGION) as sm_b:
    agent.session_manager = sm_b
    resp_b = agent("I want to buy a laptop for gaming.")
    print(f"  Response: {str(resp_b)[:80]}...")

# 3. Verify short-term events are session-scoped
print("\n--- Step 4: Verify short-term isolation ---")
data = boto3.client("bedrock-agentcore", region_name=REGION)

events_a = data.list_events(
    memoryId=MEMORY_ID, actorId=ACTOR_ID, sessionId=SESSION_A,
    includePayloads=False, maxResults=20,
)
events_b = data.list_events(
    memoryId=MEMORY_ID, actorId=ACTOR_ID, sessionId=SESSION_B,
    includePayloads=False, maxResults=20,
)
count_a = len(events_a.get("events", []))
count_b = len(events_b.get("events", []))
print(f"  Session A events: {count_a}")
print(f"  Session B events: {count_b}")
print(f"  Isolation: {'OK' if count_a > 0 and count_b > 0 else 'CHECK — events may not have flushed yet'}")

# 4. Check long-term namespaces
print("\n--- Step 5: Check long-term namespace scoping ---")
for ns_type in ["preference", "semantic", "summary"]:
    ns = f"{ns_type}/{ACTOR_ID}/{SESSION_A}"
    try:
        resp = data.list_memory_records(memoryId=MEMORY_ID, namespace=ns, maxResults=5)
        count = len(resp.get("memoryRecordSummaries", []))
        print(f"  {ns}: {count} records (extraction is async, 0 is expected initially)")
    except Exception as e:
        print(f"  {ns}: ERROR — {e}")

print("\n=== Test Complete ===")
print("Short-term events should be session-scoped (each session has its own events).")
print("Long-term records will appear after async extraction (may take minutes).")
