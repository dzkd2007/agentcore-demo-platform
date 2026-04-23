"""Local test: verify AgentCoreMemorySessionManager writes conversation events.

Run: cd agentcoretest && uv run python scripts/test_memory_local.py
"""

import os
import json
import time
import boto3
from datetime import datetime

from strands import Agent
from strands.models.bedrock import BedrockModel
from bedrock_agentcore.memory.integrations.strands.config import AgentCoreMemoryConfig, RetrievalConfig
from bedrock_agentcore.memory.integrations.strands.session_manager import AgentCoreMemorySessionManager

REGION = "us-east-1"
MEMORY_ID = "<MEMORY_ID>"
MODEL_ID = "us.anthropic.claude-sonnet-4-20250514-v1:0"
ACTOR_ID = "test_local"
SESSION_ID = f"test-local-{int(time.time())}"

print(f"=== Memory Local Test ===")
print(f"Memory ID: {MEMORY_ID}")
print(f"Actor ID:  {ACTOR_ID}")
print(f"Session ID: {SESSION_ID}")
print()

# 1. Create agent
model = BedrockModel(model_id=MODEL_ID, region_name=REGION)
agent = Agent(model=model, system_prompt="You are a helpful assistant. Reply briefly.")

# 2. Create memory config with LTM retrieval
config = AgentCoreMemoryConfig(
    memory_id=MEMORY_ID,
    session_id=SESSION_ID,
    actor_id=ACTOR_ID,
    retrieval_config={
        "preference": RetrievalConfig(top_k=5, relevance_score=0.5),
        "semantic": RetrievalConfig(top_k=10, relevance_score=0.3),
    },
)

# 3. Use context manager — this should flush events on exit
print("--- Running agent with memory context manager ---")
with AgentCoreMemorySessionManager(
    agentcore_memory_config=config, region_name=REGION,
) as session_manager:
    agent.session_manager = session_manager
    print(f"Session manager type: {type(session_manager)}")
    print(f"Pending messages before: {session_manager.pending_message_count()}")

    response = agent("Hello, my name is Alice and I like pizza.")
    print(f"Agent response: {str(response)[:100]}...")
    print(f"Pending messages after agent call: {session_manager.pending_message_count()}")

print("--- Context manager exited (should have flushed) ---")
print()

# 4. Verify events were written
print("--- Checking Memory API for events ---")
client = boto3.client("bedrock-agentcore", region_name=REGION)

try:
    resp = client.list_events(
        memoryId=MEMORY_ID,
        actorId=ACTOR_ID,
        sessionId=SESSION_ID,
        includePayloads=True,
        maxResults=20,
    )
    events = resp.get("events", [])
    print(f"Total events: {len(events)}")
    for i, ev in enumerate(events):
        print(f"\n  Event {i}: id={ev['eventId']}")
        print(f"    timestamp: {ev['eventTimestamp']}")
        for p in ev.get("payload", []):
            if "conversational" in p:
                conv = p["conversational"]
                print(f"    type: conversational")
                print(f"    role: {conv.get('role')}")
                text = conv.get("content", {}).get("text", "")
                print(f"    text: {text[:100]}...")
            elif "blob" in p:
                print(f"    type: blob")
                print(f"    blob: {str(p['blob'])[:150]}...")
            else:
                print(f"    type: unknown — {list(p.keys())}")
except Exception as e:
    print(f"ERROR listing events: {e}")

# 5. Check long-term memory
print("\n--- Checking Long-term Memory ---")
for ns in ["preference", "semantic"]:
    try:
        resp = client.list_memory_records(
            memoryId=MEMORY_ID,
            namespace=ns,
            maxResults=10,
        )
        records = resp.get("memoryRecordSummaries", [])
        print(f"  {ns}: {len(records)} records")
        for r in records:
            print(f"    - {r.get('content', {}).get('text', '')[:80]}...")
    except Exception as e:
        print(f"  {ns}: ERROR — {e}")

print("\n=== Done ===")
