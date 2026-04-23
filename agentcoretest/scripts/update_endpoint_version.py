"""Update the CDK-created endpoint to the latest runtime version."""

import json
import time
import boto3

REGION = "us-east-1"
ACCOUNT = "<ACCOUNT_ID>"
RUNTIME_ID = "ecommerce_order_agent-TAaUBxHAHk"
ENDPOINT_ID = "ecommerce_order_agent_endpoint"

ac_control = boto3.client("bedrock-agentcore-control", region_name=REGION)
ac_invoke = boto3.client("bedrock-agentcore", region_name=REGION)


def check_current():
    """Show current endpoint versions."""
    resp = ac_control.list_agent_runtime_endpoints(
        agentRuntimeId=RUNTIME_ID
    )
    for ep in resp.get("runtimeEndpoints", []):
        print(f"  {ep['id']}: liveVersion={ep.get('liveVersion')}, status={ep['status']}")
    return resp


def get_runtime_version():
    """Get current runtime version."""
    resp = ac_control.get_agent_runtime(agentRuntimeId=RUNTIME_ID)
    return resp["agentRuntimeVersion"]


def update_endpoint():
    """Update the CDK endpoint to latest version."""
    version = get_runtime_version()
    print(f"Runtime version: {version}")
    print(f"Updating endpoint {ENDPOINT_ID} to version {version}...")

    try:
        resp = ac_control.update_agent_runtime_endpoint(
            agentRuntimeId=RUNTIME_ID,
            endpointName=ENDPOINT_ID,
            agentRuntimeVersion=version,
        )
        print(f"  Update response: {resp.get('status', resp)}")
    except Exception as e:
        print(f"  Error: {e}")


def try_invoke_with_endpoint():
    """Try invoking via the runtime ARN (DEFAULT qualifier)."""
    arn = f"arn:aws:bedrock-agentcore:{REGION}:{ACCOUNT}:runtime/{RUNTIME_ID}"
    payload = json.dumps({"prompt": "hello"})
    session = "test-ecommerce-invoke-session-12345678"
    print(f"\nInvoking runtime: {arn}")
    start = time.time()
    try:
        resp = ac_invoke.invoke_agent_runtime(
            agentRuntimeArn=arn,
            runtimeSessionId=session,
            payload=payload,
            qualifier="DEFAULT",
        )
        elapsed = time.time() - start
        body = resp.get("body")
        raw = body.read().decode("utf-8")[:300] if body else "(no body)"
        print(f"  Status: {resp['ResponseMetadata']['HTTPStatusCode']}")
        print(f"  Time: {elapsed:.2f}s")
        print(f"  Body: {raw}")
    except Exception as e:
        elapsed = time.time() - start
        print(f"  ERROR ({elapsed:.2f}s): {e}")


if __name__ == "__main__":
    print("Current endpoints:")
    check_current()
    print()
    update_endpoint()
    print()
    print("After update:")
    check_current()
    print()
    try_invoke_with_endpoint()
