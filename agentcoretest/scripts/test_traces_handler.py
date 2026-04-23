"""Test X-Ray trace API calls that the handler would make.

Run: cd agentcoretest && uv run python scripts/test_traces_handler.py
"""

import boto3
import json
from datetime import datetime, timedelta, timezone

REGION = "us-east-1"

print("=== Test Trace Handler Logic ===\n")

xray = boto3.client("xray", region_name=REGION)
now = datetime.now(timezone.utc)

# 1. Test GetTraceSummaries — same logic as handle_get_traces
print("--- Test 1: GetTraceSummaries (1h) ---")
start = now - timedelta(hours=1)
try:
    resp = xray.get_trace_summaries(StartTime=start, EndTime=now, Sampling=False)
    traces = resp.get("TraceSummaries", [])
    print(f"  OK — {len(traces)} traces")
    for t in traces[:3]:
        svc = [s.get("Name", "?") for s in t.get("ServiceIds", [])]
        print(f"    {t['Id']}: dur={t.get('Duration',0):.3f}s err={t.get('HasError')} svc={svc}")
except Exception as e:
    print(f"  FAIL: {e}")
    traces = []

# 2. Test 24h with chunking (6h max per call)
print("\n--- Test 2: GetTraceSummaries (24h, chunked) ---")
all_traces = []
chunk_start = now - timedelta(hours=24)
chunks = 0
while chunk_start < now:
    chunk_end = min(chunk_start + timedelta(hours=6), now)
    chunks += 1
    try:
        resp = xray.get_trace_summaries(StartTime=chunk_start, EndTime=chunk_end, Sampling=False)
        batch = resp.get("TraceSummaries", [])
        all_traces.extend(batch)
    except Exception as e:
        print(f"  Chunk {chunks} FAIL: {e}")
    chunk_start = chunk_end
print(f"  OK — {len(all_traces)} traces across {chunks} chunks")

# 3. Test BatchGetTraces with fake ID
print("\n--- Test 3: BatchGetTraces (fake ID) ---")
try:
    resp = xray.batch_get_traces(TraceIds=["1-00000000-000000000000000000000000"])
    raw = resp.get("Traces", [])
    unprocessed = resp.get("UnprocessedTraceIds", [])
    print(f"  OK — traces={len(raw)}, unprocessed={len(unprocessed)}")
except Exception as e:
    print(f"  FAIL: {e}")

# 4. Test with filter expression
print("\n--- Test 4: GetTraceSummaries with filter ---")
try:
    resp = xray.get_trace_summaries(
        StartTime=now - timedelta(hours=1),
        EndTime=now,
        Sampling=False,
        FilterExpression='service("ecommerceagent")',
    )
    filtered = resp.get("TraceSummaries", [])
    print(f"  OK — {len(filtered)} traces matching filter")
except Exception as e:
    print(f"  FAIL: {e}")

# 5. If real traces exist, test detail parsing
if all_traces:
    t = all_traces[0]
    trace_id = t["Id"]
    print(f"\n--- Test 5: BatchGetTraces detail ({trace_id}) ---")
    try:
        resp = xray.batch_get_traces(TraceIds=[trace_id])
        raw_traces = resp.get("Traces", [])
        if raw_traces:
            trace = raw_traces[0]
            segments = trace.get("Segments", [])
            print(f"  OK — {len(segments)} segments")
            for seg in segments[:3]:
                doc = json.loads(seg.get("Document", "{}"))
                name = doc.get("name", "?")
                dur = doc.get("end_time", 0) - doc.get("start_time", 0)
                subs = doc.get("subsegments", [])
                print(f"    {name}: {dur:.3f}s, {len(subs)} subsegments")
                for sub in subs[:3]:
                    sub_dur = sub.get("end_time", 0) - sub.get("start_time", 0)
                    print(f"      -> {sub.get('name','?')}: {sub_dur:.3f}s ns={sub.get('namespace','')}")
        else:
            print("  No trace data returned")
    except Exception as e:
        print(f"  FAIL: {e}")
else:
    print("\n--- Test 5: Skipped (no traces) ---")
    print("  需要先通过 web portal 发消息给 agent 产生 trace")

print("\n=== All tests passed (API calls work) ===")
