"""Query Gateway details from CloudFormation."""

import boto3
import json

REGION = "us-east-1"
cf = boto3.client("cloudformation", region_name=REGION)
ac = boto3.client("bedrock-agentcore-control", region_name=REGION)

# Get from Agent stack
print("=== Agent Stack Outputs ===")
try:
    resp = cf.describe_stacks(StackName="AgentCoreDemoAgent")
    for o in resp["Stacks"][0].get("Outputs", []):
        print(f"  {o['OutputKey']}: {o['OutputValue']}")
except Exception as e:
    print(f"  Error: {e}")

# Try to get gateway by known ID
print("\n=== Gateway Detail ===")
gw_id = "<GATEWAY_ID>"
try:
    detail = ac.get_gateway(gatewayIdentifier=gw_id)
    print(f"  name: {detail.get('name')}")
    print(f"  gatewayId: {detail.get('gatewayId')}")
    print(f"  status: {detail.get('status')}")
    print(f"  authorizerType: {detail.get('authorizerType')}")
    print(f"  protocolType: {detail.get('protocolType')}")
    print(f"  gatewayUrl: {detail.get('gatewayUrl', 'N/A')}")
    auth = detail.get("authorizerConfiguration", {})
    print(f"  authorizerConfiguration:")
    print(f"    {json.dumps(auth, indent=4, default=str)}")
except Exception as e:
    print(f"  Error: {e}")
