#!/usr/bin/env python3
"""P0 Checkpoint — Verify all 8 runtime agents initialize successfully.

Invokes each agent with a simple "hello" prompt and records:
- Runtime ID
- Endpoint ID
- Response status (200 or error)
- Response time (seconds)
- Response body snippet
"""

import json
import time

import boto3

REGION = "us-east-1"
TIMEOUT_SECONDS = 30

# All 8 agent runtimes with their IDs and named endpoint IDs
AGENTS = [
    {
        "name": "knowledge_chat_agent",
        "runtime_id": "<KC_RUNTIME_ID>",
        "endpoint_id": "knowledge_chat_agent_endpoint",
    },
    {
        "name": "ecommerce_order_agent",
        "runtime_id": "ecommerce_order_agent-TAaUBxHAHk",
        "endpoint_id": "ecommerce_order_agent_endpoint",
    },
    {
        "name": "agent_builder_orchestrator",
        "runtime_id": "<AB_RUNTIME_ID>",
        "endpoint_id": "agent_builder_orchestrator_endpoint",
    },
    {
        "name": "requirements_agent",
        "runtime_id": "requirements_agent-6U6wtE78wp",
        "endpoint_id": "requirements_agent_endpoint",
    },
    {
        "name": "code_generator_agent",
        "runtime_id": "code_generator_agent-I0nrCm3v66",
        "endpoint_id": "code_generator_agent_endpoint",
    },
    {
        "name": "tool_designer_agent",
        "runtime_id": "tool_designer_agent-UzEUrbHNoA",
        "endpoint_id": "tool_designer_agent_endpoint",
    },
    {
        "name": "reviewer_agent",
        "runtime_id": "reviewer_agent-nUACxnD9f1",
        "endpoint_id": "reviewer_agent_endpoint",
    },
    {
        "name": "deployment_agent",
        "runtime_id": "deployment_agent-mWoyIP93Vb",
        "endpoint_id": "deployment_agent_endpoint",
    },
]


def invoke_agent(client, agent_info):
    """Invoke a single agent and return result dict."""
    name = agent_info["name"]
    runtime_arn = f"arn:aws:bedrock-agentcore:{REGION}:<ACCOUNT_ID>:runtime/{agent_info['runtime_id']}"
    payload = json.dumps({"prompt": "hello"})

    result = {
        "name": name,
        "runtime_id": agent_info["runtime_id"],
        "endpoint_id": agent_info["endpoint_id"],
        "status": None,
        "response_time_s": None,
        "response_snippet": None,
        "error": None,
    }

    start = time.time()
    try:
        response = client.invoke_agent_runtime(
            agentRuntimeArn=runtime_arn,
            payload=payload,
        )
        elapsed = time.time() - start
        result["response_time_s"] = round(elapsed, 2)

        # Read the streaming body
        status_code = response.get("ResponseMetadata", {}).get("HTTPStatusCode", "?")
        result["status"] = status_code

        body = response.get("body")
        if body:
            raw = body.read().decode("utf-8", errors="replace")
            result["response_snippet"] = raw[:300]
        else:
            result["response_snippet"] = "(no body)"

    except Exception as e:
        elapsed = time.time() - start
        result["response_time_s"] = round(elapsed, 2)
        result["status"] = "ERROR"
        result["error"] = str(e)[:300]

    return result


def main():
    client = boto3.client("bedrock-agentcore", region_name=REGION)

    print("=" * 80)
    print("P0 CHECKPOINT — Verifying all 8 runtime agents initialize successfully")
    print("=" * 80)

    results = []
    all_passed = True

    for agent_info in AGENTS:
        print(f"\n--- Invoking {agent_info['name']} ---")
        result = invoke_agent(client, agent_info)
        results.append(result)

        if result["status"] == 200:
            within_timeout = result["response_time_s"] <= TIMEOUT_SECONDS
            status_str = "PASS" if within_timeout else "FAIL (timeout)"
            if not within_timeout:
                all_passed = False
            print(f"  Status: {result['status']} | Time: {result['response_time_s']}s | {status_str}")
            snippet = result["response_snippet"] or ""
            print(f"  Response: {snippet[:150]}...")
        else:
            all_passed = False
            print(f"  Status: {result['status']} | Time: {result['response_time_s']}s | FAIL")
            if result["error"]:
                print(f"  Error: {result['error'][:200]}")

    # Summary table
    print("\n" + "=" * 80)
    print("SUMMARY")
    print("=" * 80)
    print(f"{'Agent':<35} {'Runtime ID':<40} {'Endpoint ID':<40} {'Status':<8} {'Time(s)':<10}")
    print("-" * 133)
    for r in results:
        print(f"{r['name']:<35} {r['runtime_id']:<40} {r['endpoint_id']:<40} {str(r['status']):<8} {str(r['response_time_s']):<10}")

    print("-" * 133)
    if all_passed:
        print("\nRESULT: ALL 8 AGENTS PASSED — P0 checkpoint verified successfully!")
    else:
        failed = [r for r in results if r["status"] != 200 or (r["response_time_s"] and r["response_time_s"] > TIMEOUT_SECONDS)]
        print(f"\nRESULT: {len(failed)} AGENT(S) FAILED — investigation needed")
        for f in failed:
            print(f"  FAILED: {f['name']} — status={f['status']}, error={f.get('error', 'timeout')}")

    return all_passed, results


if __name__ == "__main__":
    passed, _ = main()
    exit(0 if passed else 1)
