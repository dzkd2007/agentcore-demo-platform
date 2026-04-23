"""Check runtime status and try multiple invocation approaches."""

import json
import time
import boto3

REGION = "us-east-1"
ACCOUNT = "<ACCOUNT_ID>"
RUNTIME_ID = "ecommerce_order_agent-TAaUBxHAHk"

ac_control = boto3.client("bedrock-agentcore-control", region_name=REGION)
ac_invoke = boto3.client("bedrock-agentcore", region_name=REGION)


def check_runtime():
    """Check runtime status."""
    resp = ac_control.get_agent_runtime(agentRuntimeId=RUNTIME_ID)
    print(f"Runtime status: {resp['status']}")
    print(f"Version: {resp['agentRuntimeVersion']}")
    return resp


def list_endpoints():
    """List all endpoints and their versions."""
    resp = ac_control.list_agent_runtime_endpoints(agentRuntimeId=RUNTIME_ID)
    for ep in resp.get("runtimeEndpoints", []):
        print(f"  Endpoint: {ep['id']}")
        print(f"    liveVersion: {ep.get('liveVersion')}")
        print(f"    status: {ep['status']}")
        print(f"    ARN: {ep['agentRuntimeEndpointArn']}")
        print()
    return resp


def try_invoke_default():
    """Try invoking via the DEFAULT endpoint."""
    arn = f"arn:aws:bedrock-agentcore:{REGION}:{ACCOUNT}:runtime/{RUNTIME_ID}"
    payload = json.dumps({"prompt": "hello"})
    print(f"Invoking DEFAULT: {arn}")
    start = time.time()
    try:
        resp = ac_invoke.invoke_agent_runtime(
            agentRuntimeArn=arn,
            payload=payload,
        )
        elapsed = time.time() - start
        status = resp.get("ResponseMetadata", {}).get("HTTPStatusCode")
        body = resp.get("body")
        raw = body.read().decode("utf-8")[:300] if body else "(no body)"
        print(f"  Status: {status} | Time: {elapsed:.2f}s")
        print(f"  Body: {raw}")
    except Exception as e:
        elapsed = time.time() - start
        print(f"  ERROR ({elapsed:.2f}s): {e}")


def try_invoke_with_session():
    """Try invoking with a session ID (33+ chars required)."""
    arn = f"arn:aws:bedrock-agentcore:{REGION}:{ACCOUNT}:runtime/{RUNTIME_ID}"
    payload = json.dumps({"prompt": "hello"})
    session = "test-session-ecommerce-agent-12345678"
    print(f"Invoking with session: {session}")
    start = time.time()
    try:
        resp = ac_invoke.invoke_agent_runtime(
            agentRuntimeArn=arn,
            runtimeSessionId=session,
            payload=payload,
        )
        elapsed = time.time() - start
        status = resp.get("ResponseMetadata", {}).get("HTTPStatusCode")
        body = resp.get("body")
        raw = body.read().decode("utf-8")[:300] if body else "(no body)"
        print(f"  Status: {status} | Time: {elapsed:.2f}s")
        print(f"  Body: {raw}")
    except Exception as e:
        elapsed = time.time() - start
        print(f"  ERROR ({elapsed:.2f}s): {e}")


if __name__ == "__main__":
    print("=" * 60)
    print("Runtime Status Check")
    print("=" * 60)
    check_runtime()

    print("\n" + "=" * 60)
    print("Endpoints")
    print("=" * 60)
    list_endpoints()

    print("=" * 60)
    print("Invoke Attempt 1 (cold start)")
    print("=" * 60)
    try_invoke_default()

    print("\n" + "=" * 60)
    print("Invoke Attempt 2 (warm?)")
    print("=" * 60)
    try_invoke_default()

    print("\n" + "=" * 60)
    print("Invoke Attempt 3 (with session)")
    print("=" * 60)
    try_invoke_with_session()
