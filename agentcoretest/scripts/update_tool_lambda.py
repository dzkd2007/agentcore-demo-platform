"""Update a single tool Lambda function code."""

import os
import sys
import tempfile
import zipfile
import boto3

REGION = "us-east-1"
lambda_client = boto3.client("lambda", region_name=REGION)

fn_name = sys.argv[1] if len(sys.argv) > 1 else "agentcore-demo-tool-create-order"
base_dir = os.path.join(os.path.dirname(__file__), "..")

tmp = tempfile.NamedTemporaryFile(suffix=".zip", delete=False)
tmp.close()
count = 0
with zipfile.ZipFile(tmp.name, "w", zipfile.ZIP_DEFLATED) as zf:
    for inc in ["backend"]:
        d = os.path.join(base_dir, inc)
        for root, dirs, files in os.walk(d):
            dirs[:] = [x for x in dirs if x != "__pycache__"]
            for f in files:
                if f.endswith(".pyc"):
                    continue
                full = os.path.join(root, f)
                arc = os.path.relpath(full, base_dir)
                zf.write(full, arc)
                count += 1

print(f"Packaged {count} files")
with open(tmp.name, "rb") as f:
    resp = lambda_client.update_function_code(
        FunctionName=fn_name, ZipFile=f.read()
    )
    print(f"Updated: {resp['FunctionName']}")
os.unlink(tmp.name)
