"""Update all 7 tool Lambda functions."""

import os
import tempfile
import zipfile
import boto3

REGION = "us-east-1"
lambda_client = boto3.client("lambda", region_name=REGION)
base_dir = os.path.join(os.path.dirname(__file__), "..")

TOOLS = [
    "agentcore-demo-tool-query-products",
    "agentcore-demo-tool-get-product-detail",
    "agentcore-demo-tool-query-orders",
    "agentcore-demo-tool-create-order",
    "agentcore-demo-tool-update-order-status",
    "agentcore-demo-tool-cancel-order",
    "agentcore-demo-tool-create-product",
]

# Package backend code
tmp = tempfile.NamedTemporaryFile(suffix=".zip", delete=False)
tmp.close()
count = 0
with zipfile.ZipFile(tmp.name, "w", zipfile.ZIP_DEFLATED) as zf:
    for root, dirs, files in os.walk(os.path.join(base_dir, "backend")):
        dirs[:] = [d for d in dirs if d != "__pycache__"]
        for f in files:
            if f.endswith(".pyc"):
                continue
            full = os.path.join(root, f)
            arc = os.path.relpath(full, base_dir)
            zf.write(full, arc)
            count += 1

print(f"Packaged {count} files")

with open(tmp.name, "rb") as f:
    zip_data = f.read()

for fn in TOOLS:
    resp = lambda_client.update_function_code(
        FunctionName=fn, ZipFile=zip_data
    )
    print(f"  Updated: {fn}")

os.unlink(tmp.name)
print("Done!")
