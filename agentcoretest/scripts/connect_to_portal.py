"""Get new Runtime ARN and update DynamoDB agent-registry for web portal."""

import boto3
import json

REGION = "us-east-1"
ACCOUNT = "<ACCOUNT_ID>"
REGISTRY_TABLE = "agentcoredemodata-agent-registry"

ac = boto3.client("bedrock-agentcore-control", region_name=REGION)
cf = boto3.client("cloudformation", region_name=REGION)
ddb = boto3.resource("dynamodb", region_name=REGION)

# Step 1: Get the new Runtime ARN from the agentcore CLI stack
print("=== Step 1: Find new Runtime ARN ===")
stack_name = "AgentCore-ecommerceagent-default"
try:
    resources = cf.list_stack_resources(StackName=stack_name)
    for r in resources["StackResourceSummaries"]:
        rt = r["ResourceType"]
        lid = r["LogicalResourceId"]
        pid = r.get("PhysicalResourceId", "")
        if "Runtime" in rt or "runtime" in lid.lower():
            print(f"  {lid}: {rt} = {pid}")
except Exception as e:
    print(f"  Error: {e}")

# Step 2: List all runtimes to find the new one
print("\n=== Step 2: List runtimes with 'test' in name ===")
new_runtime_arn = None
try:
    resp = ac.list_agent_runtimes()
    for rt in resp.get("agentRuntimeSummaries", []):
        name = rt.get("agentRuntimeName", "")
        rid = rt.get("agentRuntimeId", "")
        status = rt.get("status", "")
        arn = f"arn:aws:bedrock-agentcore:{REGION}:{ACCOUNT}:runtime/{rid}"
        if "test" in name.lower() or "ecommerce" in name.lower():
            print(f"  {name} ({rid}): {status}")
            print(f"    ARN: {arn}")
            if "test" in name.lower():
                new_runtime_arn = arn
except Exception as e:
    print(f"  Error: {e}")

# Step 3: Show current DynamoDB entry
print("\n=== Step 3: Current DynamoDB entry ===")
table = ddb.Table(REGISTRY_TABLE)
resp = table.get_item(Key={"agent_id": "ecommerce-order-agent"})
item = resp.get("Item", {})
print(f"  endpoint: {item.get('endpoint', 'N/A')}")
print(f"  status: {item.get('status', 'N/A')}")

# Step 4: Update if we found the new ARN
if new_runtime_arn:
    print(f"\n=== Step 4: Updating endpoint to {new_runtime_arn} ===")
    table.update_item(
        Key={"agent_id": "ecommerce-order-agent"},
        UpdateExpression="SET endpoint = :ep",
        ExpressionAttributeValues={":ep": new_runtime_arn},
    )
    print("  Done!")

    # Verify
    resp = table.get_item(Key={"agent_id": "ecommerce-order-agent"})
    print(f"  New endpoint: {resp['Item']['endpoint']}")
else:
    print("\n  Could not find new runtime ARN automatically.")
    print("  Run 'agentcore status' to get the runtime ID.")
