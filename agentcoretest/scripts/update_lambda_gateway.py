"""Update Lambda Gateway code to fix response parsing."""

import os
import tempfile
import zipfile
import boto3

REGION = "us-east-1"
FUNCTION_NAME = "agentcore-demo-lambda-gateway"

lambda_client = boto3.client("lambda", region_name=REGION)

base_dir = os.path.join(os.path.dirname(__file__), "..")
base_dir = os.path.abspath(base_dir)

INCLUDE_DIRS = ["backend"]
INCLUDE_FILES = ["app.py", "main.py", "pyproject.toml"]

tmp = tempfile.NamedTemporaryFile(suffix=".zip", delete=False)
tmp.close()

count = 0
with zipfile.ZipFile(tmp.name, "w", zipfile.ZIP_DEFLATED) as zf:
    for inc_dir in INCLUDE_DIRS:
        dir_path = os.path.join(base_dir, inc_dir)
        for root, dirs, files in os.walk(dir_path):
            dirs[:] = [d for d in dirs if d != "__pycache__"]
            for f in files:
                if f.endswith(".pyc"):
                    continue
                full = os.path.join(root, f)
                arcname = os.path.relpath(full, base_dir)
                zf.write(full, arcname)
                count += 1
    for f in INCLUDE_FILES:
        fp = os.path.join(base_dir, f)
        if os.path.exists(fp):
            zf.write(fp, f)
            count += 1

print(f"Packaged {count} files")

with open(tmp.name, "rb") as f:
    data = f.read()
    print(f"Zip size: {len(data)} bytes")
    resp = lambda_client.update_function_code(
        FunctionName=FUNCTION_NAME,
        ZipFile=data,
    )
    print(f"Updated: {resp['FunctionName']}")
    print(f"  LastModified: {resp['LastModified']}")

os.unlink(tmp.name)
print("Done!")
