"""Deploy a single runtime package to AgentCore Runtime.

Usage:
    uv run python deploy_single_runtime.py ecommerce_order_agent
"""

import json
import os
import sys
import tempfile
import time
import zipfile

import boto3

S3_BUCKET = "cdk-hnb659fds-assets-<ACCOUNT_ID>-us-east-1"
S3_PREFIX = "runtime-fix-deploy"
REGION = "us-east-1"

AGENTS = {
    "knowledge_chat_agent": (
        "<KC_RUNTIME_ID>",
        "arn:aws:iam::<ACCOUNT_ID>:role/agentcore-demo-knowledge-chat-agent-role",
    ),
    "ecommerce_order_agent": (
        "ecommerce_order_agent-TAaUBxHAHk",
        "arn:aws:iam::<ACCOUNT_ID>:role/agentcore-demo-ecommerce-order-agent-role",
    ),
    "agent_builder_orchestrator": (
        "<AB_RUNTIME_ID>",
        "arn:aws:iam::<ACCOUNT_ID>:role/agentcore-demo-agent-base-role",
    ),
    "requirements_agent": (
        "requirements_agent-6U6wtE78wp",
        "arn:aws:iam::<ACCOUNT_ID>:role/agentcore-demo-agent-base-role",
    ),
    "code_generator_agent": (
        "code_generator_agent-I0nrCm3v66",
        "arn:aws:iam::<ACCOUNT_ID>:role/agentcore-demo-agent-base-role",
    ),
    "tool_designer_agent": (
        "tool_designer_agent-UzEUrbHNoA",
        "arn:aws:iam::<ACCOUNT_ID>:role/agentcore-demo-agent-base-role",
    ),
    "reviewer_agent": (
        "reviewer_agent-nUACxnD9f1",
        "arn:aws:iam::<ACCOUNT_ID>:role/agentcore-demo-agent-base-role",
    ),
    "deployment_agent": (
        "deployment_agent-mWoyIP93Vb",
        "arn:aws:iam::<ACCOUNT_ID>:role/agentcore-demo-deployment-agent-role",
    ),
}

PACKAGES_DIR = os.path.join(os.path.dirname(__file__), "runtime_packages")

s3_client = boto3.client("s3", region_name=REGION)
ac_client = boto3.client("bedrock-agentcore-control", region_name=REGION)


def package_agent(agent_name):
    agent_dir = os.path.join(PACKAGES_DIR, agent_name)
    if not os.path.isdir(agent_dir):
        print(f"ERROR: {agent_dir} not found")
        return None
    tmp = tempfile.NamedTemporaryFile(suffix=".zip", delete=False)
    tmp.close()
    with zipfile.ZipFile(tmp.name, "w", zipfile.ZIP_DEFLATED) as zf:
        for root, _dirs, files in os.walk(agent_dir):
            for f in files:
                if f.startswith(".") or "__pycache__" in root:
                    continue
                full = os.path.join(root, f)
                arcname = os.path.relpath(full, agent_dir)
                zf.write(full, arcname)
    print(f"  Packaged {agent_name} -> {tmp.name}")
    return tmp.name


def upload_to_s3(zip_path, agent_name):
    s3_key = f"{S3_PREFIX}/{agent_name}.zip"
    try:
        s3_client.upload_file(zip_path, S3_BUCKET, s3_key)
        print(f"  Uploaded to s3://{S3_BUCKET}/{s3_key}")
        return s3_key
    except Exception as e:
        print(f"  ERROR uploading: {e}")
        return None


def update_runtime(agent_name, runtime_id, role_arn, s3_key):
    try:
        resp = ac_client.update_agent_runtime(
            agentRuntimeId=runtime_id,
            agentRuntimeArtifact={
                "codeConfiguration": {
                    "code": {"s3": {"bucket": S3_BUCKET, "prefix": s3_key}},
                    "entryPoint": ["main.py"],
                    "runtime": "PYTHON_3_12",
                }
            },
            roleArn=role_arn,
            networkConfiguration={"networkMode": "PUBLIC"},
        )
        version = resp.get("agentRuntimeVersion", "?")
        status = resp.get("status", "?")
        print(f"  Updated runtime (version: {version}, status: {status})")
        return True
    except Exception as e:
        print(f"  ERROR updating runtime: {e}")
        return False


def wait_for_ready(runtime_id, max_wait=300, poll_interval=15):
    start = time.time()
    while (time.time() - start) < max_wait:
        try:
            resp = ac_client.get_agent_runtime(agentRuntimeId=runtime_id)
            status = resp.get("status", "UNKNOWN")
            elapsed = int(time.time() - start)
            print(f"  [{elapsed}s] Status: {status}")
            if status == "READY":
                return True
            if status in ("FAILED", "DELETE_FAILED"):
                print(f"  FAILED! Status: {status}")
                return False
        except Exception as e:
            print(f"  Poll error: {e}")
        time.sleep(poll_interval)
    print(f"  TIMEOUT after {max_wait}s")
    return False


def invoke_test(runtime_id):
    """Quick smoke test — invoke with 'hello'."""
    client = boto3.client("bedrock-agentcore", region_name=REGION)
    runtime_arn = f"arn:aws:bedrock-agentcore:{REGION}:<ACCOUNT_ID>:runtime/{runtime_id}"
    payload = json.dumps({"prompt": "hello"})

    print(f"  Invoking {runtime_arn}...")
    start = time.time()
    try:
        response = client.invoke_agent_runtime(
            agentRuntimeArn=runtime_arn,
            payload=payload,
        )
        elapsed = time.time() - start
        status = response.get("ResponseMetadata", {}).get("HTTPStatusCode", "?")
        body = response.get("body")
        if body:
            raw = body.read().decode("utf-8", errors="replace")[:300]
        else:
            raw = "(no body)"
        print(f"  Status: {status} | Time: {elapsed:.2f}s")
        print(f"  Response: {raw[:200]}")
        return status == 200
    except Exception as e:
        elapsed = time.time() - start
        print(f"  ERROR ({elapsed:.2f}s): {e}")
        return False


def main():
    if len(sys.argv) < 2:
        print("Usage: uv run python deploy_single_runtime.py <agent_name>")
        print(f"Available: {', '.join(AGENTS.keys())}")
        sys.exit(1)

    agent_name = sys.argv[1]
    if agent_name not in AGENTS:
        print(f"Unknown agent: {agent_name}")
        print(f"Available: {', '.join(AGENTS.keys())}")
        sys.exit(1)

    runtime_id, role_arn = AGENTS[agent_name]

    print(f"{'=' * 60}")
    print(f"Deploying {agent_name} ({runtime_id})")
    print(f"{'=' * 60}")

    # 1. Package
    zip_path = package_agent(agent_name)
    if not zip_path:
        sys.exit(1)

    # 2. Upload to S3
    s3_key = upload_to_s3(zip_path, agent_name)
    os.unlink(zip_path)
    if not s3_key:
        sys.exit(1)

    # 3. Update runtime
    if not update_runtime(agent_name, runtime_id, role_arn, s3_key):
        sys.exit(1)

    # 4. Wait for READY
    print(f"\nWaiting for runtime to become READY...")
    if not wait_for_ready(runtime_id):
        sys.exit(1)

    # 5. Smoke test
    print(f"\nSmoke test — invoking with 'hello'...")
    if invoke_test(runtime_id):
        print(f"\n{'=' * 60}")
        print(f"SUCCESS — {agent_name} deployed and responding!")
        print(f"{'=' * 60}")
    else:
        print(f"\nWARNING — deploy succeeded but invocation failed")
        sys.exit(1)


if __name__ == "__main__":
    main()
