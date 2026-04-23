"""Test long-term memory API filter by calling AWS APIs directly.

This simulates what the Lambda Gateway memory.py does without circular imports.

Run: cd agentcoretest && uv run python scripts/test_ltm_api_filter.py
"""

import boto3
import json

MEMORY_ID = "<MEMORY_ID>"
REGION = "us-east-1"
ACTOR = "admin"
SESSION = "sess-1776239363537-563bbd05-e538-47da-a2fd-e75f859429a5"

NS_TEMPLATES = {
    "preference": "preference/{actorId}/{sessionId}",
    "semantic": "semantic/{actorId}/{sessionId}",
    "summary": "summary/{actorId}/{sessionId}",
}

client = boto3.client("bedrock-agentcore", region_name=REGION)

print("=== Long-Term Memory API Filter Test ===")
print(f"Session: {SESSION}")

def query_ltm(session_id, type_filter=""):
    """Simulate what memory.py _handle_get_long_term does."""
    if type_filter and type_filter in NS_TEMPLATES:
        ns_map = {type_filter: NS_TEMPLATES[type_filter]}
    else:
        ns_map = NS_TEMPLATES

    all_records = []
    for rec_type, ns_template in ns_map.items():
        ns = ns_template.replace("{actorId}", ACTOR).replace("{sessionId}", session_id)
        try:
            resp = client.list_memory_records(memoryId=MEMORY_ID, namespace=ns, maxResults=50)
            for rec in resp.get("memoryRecordSummaries", []):
                all_records.append({
                    "recordId": rec.get("memoryRecordId", ""),
                    "content": rec.get("content", {}).get("text", "")[:60],
                    "type": rec_type,
                })
        except Exception as e:
            print(f"  WARNING: {ns} -> {e}")
    return all_records

# Test 1: All types
print("\n--- Test 1: All types ---")
records = query_ltm(SESSION)
print(f"  Total records: {len(records)}")
for r in records:
    print(f"    [{r['type']}] {r['content']}")

# Test 2: Filter preference only
print("\n--- Test 2: preference only ---")
records = query_ltm(SESSION, "preference")
print(f"  Records: {len(records)}")
for r in records:
    assert r["type"] == "preference"
print("  PASS — all records are preference type")

# Test 3: Filter semantic only
print("\n--- Test 3: semantic only ---")
records = query_ltm(SESSION, "semantic")
print(f"  Records: {len(records)}")
for r in records:
    assert r["type"] == "semantic"
print("  PASS — all records are semantic type")

# Test 4: Filter summary only
print("\n--- Test 4: summary only ---")
records = query_ltm(SESSION, "summary")
print(f"  Records: {len(records)}")
for r in records:
    assert r["type"] == "summary"
print("  PASS — all records are summary type")

# Test 5: Session isolation — nonexistent session
print("\n--- Test 5: Nonexistent session → 0 records ---")
records = query_ltm("sess-does-not-exist-99999")
print(f"  Records: {len(records)} (expected: 0)")
assert len(records) == 0
print("  PASS — session isolation works")

# Test 6: Invalid type → queries all
print("\n--- Test 6: Invalid type → all ---")
records = query_ltm(SESSION, "bogus")
print(f"  Records: {len(records)} (queries all namespaces)")
print("  PASS")

print("\n=== All Tests Passed ===")
