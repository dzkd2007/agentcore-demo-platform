"""Update DynamoDB agent-registry with the new Runtime ARN."""

import boto3

REGION = "us-east-1"
ACCOUNT = "<ACCOUNT_ID>"
REGISTRY_TABLE = "agentcoredemodata-agent-registry"
NEW_RUNTIME_ID = "<ECOMMERCE_RUNTIME_ID>"
NEW_ARN = f"arn:aws:bedrock-agentcore:{REGION}:{ACCOUNT}:runtime/{NEW_RUNTIME_ID}"

ddb = boto3.resource("dynamodb", region_name=REGION)
table = ddb.Table(REGISTRY_TABLE)

# Verify runtime exists
ac = boto3.client("bedrock-agentcore-control", region_name=REGION)
print(f"Checking runtime {NEW_RUNTIME_ID}...")
resp = ac.get_agent_runtime(agentRuntimeId=NEW_RUNTIME_ID)
print(f"  Status: {resp['status']}")
print(f"  Name: {resp['agentRuntimeName']}")

# Update DynamoDB
print(f"\nUpdating ecommerce-order-agent endpoint to:")
print(f"  {NEW_ARN}")
table.update_item(
    Key={"agent_id": "ecommerce-order-agent"},
    UpdateExpression="SET endpoint = :ep",
    ExpressionAttributeValues={":ep": NEW_ARN},
)

# Verify
resp = table.get_item(Key={"agent_id": "ecommerce-order-agent"})
item = resp["Item"]
print(f"\nVerified:")
print(f"  agent_id: {item['agent_id']}")
print(f"  endpoint: {item['endpoint']}")
print(f"  status: {item['status']}")
print("\nDone! Web portal should now route to the new agent.")
