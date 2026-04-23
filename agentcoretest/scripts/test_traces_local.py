"""Test X-Ray trace queries locally — calls AWS APIs directly.

Run: cd agentcoretest && uv run python scripts/test_traces_local.py
"""

import boto3
import json
from datetime import datetime, timedelta, timezone

REGION = "us-east-1"

print("=== Trace Local Test ===\n")

xray = boto3.client("xray", region_name=REGION)
now = datetime.now(timezone.utc)

# 1. Check trace summaries (last 1h)
print("--- Step 1: GetTraceSummaries (last 1h) ---")
start = now - timedelta(hours=1)
try:
    resp = xray.get_trace_summaries(StartTime=start, EndTime=now, Sampling=False)
    traces = resp.get("TraceSummaries", [])
    print(f"  Traces found: {len(traces)}")
    for t in traces[:5]:
        svc_names = [s.get("Name", "?") for s in t.get("ServiceIds", [])]
        print(f"  TraceId={t['Id']}")
        print(f"    Duration={t.get('Duration', 0):.3f}s, ResponseTime={t.get('ResponseTime', 0):.3f}s")
        print(f"    HasError={t.get('HasError')}, HasFault={t.get('HasFault')}, HasThrottle={t.get('HasThrottle')}")
        print(f"    HTTP: {t.get('Http', {}).get('HttpMethod', '')} {t.get('Http', {}).get('HttpStatus', '')}")
        print(f"    Services: {svc_names}")
        if t.get("Annotations"):
            print(f"    Annotations: {list(t['Annotations'].keys())}")
except Exception as e:
    print(f"  ERROR: {e}")
    traces = []

# 2. If we have traces, get detail for the first one
if traces:
    print(f"\n--- Step 2: BatchGetTraces (first trace) ---")
    trace_id = traces[0]["Id"]
    try:
        resp = xray.batch_get_traces(TraceIds=[trace_id])
        raw_traces = resp.get("Traces", [])
        print(f"  Got {len(raw_traces)} trace(s)")
        if raw_traces:
            trace = raw_traces[0]
            segments = trace.get("Segments", [])
            print(f"  Segments: {len(segments)}")
            for seg in segments[:5]:
                doc = json.loads(seg.get("Document", "{}"))
                name = doc.get("name", "?")
                start_t = doc.get("start_time", 0)
                end_t = doc.get("end_time", 0)
                duration = end_t - start_t
                subsegments = doc.get("subsegments", [])
                print(f"    Segment: {name}, duration={duration:.3f}s, subsegments={len(subsegments)}")
                print(f"      error={doc.get('error')}, fault={doc.get('fault')}")
                if doc.get("annotations"):
                    print(f"      annotations: {doc['annotations']}")
                for sub in subsegments[:3]:
                    sub_dur = sub.get("end_time", 0) - sub.get("start_time", 0)
                    print(f"      -> {sub.get('name', '?')}: {sub_dur:.3f}s, ns={sub.get('namespace', '')}")
    except Exception as e:
        print(f"  ERROR: {e}")
else:
    print("\n--- Step 2: Skipped (no traces found) ---")
    print("  提示: 你需要先通过 web portal 发一条消息给 agent 产生 trace 数据")

# 3. Try 6h window
print(f"\n--- Step 3: GetTraceSummaries (last 6h) ---")
start_6h = now - timedelta(hours=6)
try:
    resp = xray.get_trace_summaries(StartTime=start_6h, EndTime=now, Sampling=False)
    traces_6h = resp.get("TraceSummaries", [])
    print(f"  Traces found (6h): {len(traces_6h)}")
    for t in traces_6h[:3]:
        svc_names = [s.get("Name", "?") for s in t.get("ServiceIds", [])]
        print(f"    {t['Id']}: {t.get('Duration', 0):.3f}s, services={svc_names}")
except Exception as e:
    print(f"  ERROR: {e}")

print("\n=== Done ===")
