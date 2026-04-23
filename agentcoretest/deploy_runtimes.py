"""Deploy fixed runtime packages to all 8 AgentCore Runtime agents.

Uses boto3 SDK (which supports codeConfiguration) instead of AWS CLI.
Packages each runtime_packages/<agent>/ directory as a zip, uploads to S3,
and calls update_agent_runtime with the new code.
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

# Map: agent_name -> (runtime_id, role_arn)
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
    """Create a zip of the agent's runtime package directory."""
    agent_dir = os.path.join(PACKAGES_DIR, agent_name)
    if not os.path.isdir(agent_dir):
        print(f"ERROR: {agent_dir} not found")
        return None

    tmp = tempfile.NamedTemporaryFile(suffix=".zip", delete=False)
    tmp.close()
    with zipfile.ZipFile(tmp.name, "w", zipfile.ZIP_DEFLATED) as zf:
        for root, _dirs, files in os.walk(agent_dir):
            for f in files:
                full = os.path.join(root, f)
                arcname = os.path.relpath(full, agent_dir)
                zf.write(full, arcname)
    print(f"  Packaged {agent_name} -> {tmp.name}")
    return tmp.name


def upload_to_s3(zip_path, agent_name):
    """Upload zip to S3 and return the S3 key."""
    s3_key = f"{S3_PREFIX}/{agent_name}.zip"
    try:
        s3_client.upload_file(zip_path, S3_BUCKET, s3_key)
        print(f"  Uploaded to s3://{S3_BUCKET}/{s3_key}")
        return s3_key
    except Exception as e:
        print(f"  ERROR uploading {agent_name}: {e}")
        return None


def update_runtime(agent_name, runtime_id, role_arn, s3_key):
    """Call update_agent_runtime with the new code via boto3."""
    try:
        resp = ac_client.update_agent_runtime(
            agentRuntimeId=runtime_id,
            agentRuntimeArtifact={
                "codeConfiguration": {
                    "code": {
                        "s3": {
                            "bucket": S3_BUCKET,
                            "prefix": s3_key,
                        }
                    },
                    "entryPoint": ["main.py"],
                    "runtime": "PYTHON_3_12",
                }
            },
            roleArn=role_arn,
            networkConfiguration={"networkMode": "PUBLIC"},
        )
        version = resp.get("agentRuntimeVersion", "?")
        status = resp.get("status", "?")
        print(f"  Updated {agent_name} (version: {version}, status: {status})")
        return True
    except Exception as e:
        print(f"  ERROR updating {agent_name}: {e}")
        return False


def wait_for_ready(runtime_ids, max_wait=300, poll_interval=15):
    """Poll until all runtimes reach READY status."""
    pending = set(runtime_ids)
    start = time.time()
    while pending and (time.time() - start) < max_wait:
        elapsed = int(time.time() - start)
        print(f"\n  Waiting for {len(pending)} runtimes... ({elapsed}s elapsed)")
        still_pending = set()
        for rid in pending:
            try:
                resp = ac_client.get_agent_runtime(agentRuntimeId=rid)
                status = resp.get("status", "UNKNOWN")
                if status == "READY":
                    print(f"    {rid}: READY")
                elif status in ("FAILED", "DELETE_FAILED"):
                    print(f"    {rid}: {status} - FAILED!")
                else:
                    print(f"    {rid}: {status}")
                    still_pending.add(rid)
            except Exception as e:
                print(f"    {rid}: ERROR - {e}")
                still_pending.add(rid)
        pending = still_pending
        if pending:
            time.sleep(poll_interval)

    if pending:
        print(f"\n  WARNING: {len(pending)} runtimes not READY after {max_wait}s")
        for rid in pending:
            print(f"    - {rid}")
        return False
    print("\n  All runtimes are READY!")
    return True


def main():
    print("=" * 60)
    print("Deploying fixed runtime packages to 8 AgentCore Runtimes")
    print("=" * 60)

    updated_ids = []
    for agent_name, (runtime_id, role_arn) in AGENTS.items():
        print(f"\n--- {agent_name} ({runtime_id}) ---")

        zip_path = package_agent(agent_name)
        if not zip_path:
            continue

        s3_key = upload_to_s3(zip_path, agent_name)
        if not s3_key:
            os.unlink(zip_path)
            continue

        success = update_runtime(agent_name, runtime_id, role_arn, s3_key)
        if success:
            updated_ids.append(runtime_id)

        os.unlink(zip_path)

    if not updated_ids:
        print("\nNo runtimes were updated!")
        sys.exit(1)

    print(f"\n{'=' * 60}")
    print(f"Updated {len(updated_ids)}/8 runtimes. Waiting for READY...")
    print(f"{'=' * 60}")

    all_ready = wait_for_ready(updated_ids)
    if not all_ready:
        sys.exit(1)

    print(f"\n{'=' * 60}")
    print("Deployment complete! All runtimes updated and READY.")
    print(f"{'=' * 60}")


if __name__ == "__main__":
    main()
