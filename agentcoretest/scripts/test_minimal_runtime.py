"""Deploy a minimal main.py to test if the runtime init itself works."""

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
ACCOUNT = "<ACCOUNT_ID>"
RUNTIME_ID = "ecommerce_order_agent-TAaUBxHAHk"
ROLE_ARN = "arn:aws:iam::<ACCOUNT_ID>:role/agentcore-demo-ecommerce-order-agent-role"

s3_client = boto3.client("s3", region_name=REGION)
ac_client = boto3.client("bedrock-agentcore-control", region_name=REGION)
ac_invoke = boto3.client("bedrock-agentcore", region_name=REGION)

# Minimal main.py — no strands, no boto3, just echo
MINIMAL_MAIN = '''
from bedrock_agentcore.runtime import BedrockAgentCoreApp

app = BedrockAgentCoreApp()

@app.entrypoint
def handler(payload, **kwargs):
    prompt = payload.get("prompt", "") if isinstance(payload, dict) else str(payload)
    return {"result": f"Echo: {prompt}"}

if __name__ == "__main__":
    app.run()
'''

MINIMAL_PYPROJECT = '''
[project]
name = "ecommerce-order-agent"
version = "0.1.0"
requires-python = ">=3.12"
dependencies = [
    "bedrock-agentcore>=1.6.0",
]
'''


def deploy_minimal():
    # Create temp zip with minimal files
    tmp = tempfile.NamedTemporaryFile(suffix=".zip", delete=False)
    tmp.close()
    with zipfile.ZipFile(tmp.name, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("main.py", MINIMAL_MAIN)
        zf.writestr("pyproject.toml", MINIMAL_PYPROJECT)

    # Upload
    s3_key = f"{S3_PREFIX}/ecommerce_order_agent_minimal.zip"
    s3_client.upload_file(tmp.name, S3_BUCKET, s3_key)
    os.unlink(tmp.name)
    print(f"Uploaded minimal package to s3://{S3_BUCKET}/{s3_key}")

    # Update runtime
    resp = ac_client.update_agent_runtime(
        agentRuntimeId=RUNTIME_ID,
        agentRuntimeArtifact={
            "codeConfiguration": {
                "code": {"s3": {"bucket": S3_BUCKET, "prefix": s3_key}},
                "entryPoint": ["main.py"],
                "runtime": "PYTHON_3_12",
            }
        },
        roleArn=ROLE_ARN,
        networkConfiguration={"networkMode": "PUBLIC"},
    )
    print(f"Updated: version={resp.get('agentRuntimeVersion')}")

    # Wait for READY
    for i in range(20):
        time.sleep(15)
        r = ac_client.get_agent_runtime(agentRuntimeId=RUNTIME_ID)
        status = r["status"]
        print(f"  [{i*15}s] {status}")
        if status == "READY":
            break
        if status in ("FAILED",):
            print("FAILED!")
            return False

    # Invoke
    arn = f"arn:aws:bedrock-agentcore:{REGION}:{ACCOUNT}:runtime/{RUNTIME_ID}"
    print(f"\nInvoking minimal runtime...")
    start = time.time()
    try:
        resp = ac_invoke.invoke_agent_runtime(
            agentRuntimeArn=arn,
            payload=json.dumps({"prompt": "test"}),
        )
        elapsed = time.time() - start
        body = resp.get("body")
        raw = body.read().decode("utf-8")[:300] if body else "(no body)"
        print(f"  Status: {resp['ResponseMetadata']['HTTPStatusCode']}")
        print(f"  Time: {elapsed:.2f}s")
        print(f"  Body: {raw}")
        return True
    except Exception as e:
        elapsed = time.time() - start
        print(f"  ERROR ({elapsed:.2f}s): {e}")
        return False


if __name__ == "__main__":
    success = deploy_minimal()
    print(f"\nResult: {'SUCCESS' if success else 'FAILED'}")
