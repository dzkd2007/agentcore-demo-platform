"""Query deployed JWT Authorizer config from Gateway and Auth stack."""

import boto3
import json

REGION = "us-east-1"
cf = boto3.client("cloudformation", region_name=REGION)
ac = boto3.client("bedrock-agentcore-control", region_name=REGION)
cognito = boto3.client("cognito-idp", region_name=REGION)

# 1. Get Gateway details
print("=== Gateway ===")
try:
    gateways = ac.list_gateways()
    for gw in gateways.get("gateways", []):
        gw_id = gw.get("gatewayId", gw.get("id", "?"))
        name = gw.get("name", "?")
        print(f"  {name} ({gw_id})")
        print(f"    status: {gw.get('status')}")
        print(f"    authorizerType: {gw.get('authorizerType')}")

        # Get full details
        detail = ac.get_gateway(gatewayId=gw_id)
        auth_config = detail.get("authorizerConfiguration", {})
        print(f"    authorizerConfiguration: {json.dumps(auth_config, indent=6)}")
        print(f"    protocolType: {detail.get('protocolType')}")
        print(f"    gatewayUrl: {detail.get('gatewayUrl', 'N/A')}")
except Exception as e:
    print(f"  Error: {e}")

# 2. Get Auth stack outputs
print("\n=== Auth Stack Outputs ===")
try:
    resp = cf.describe_stacks(StackName="AgentCoreDemoAuth")
    outputs = resp["Stacks"][0].get("Outputs", [])
    for o in outputs:
        print(f"  {o['OutputKey']}: {o['OutputValue']}")
except Exception as e:
    print(f"  Error: {e}")

# 3. Get M2M client details
print("\n=== M2M Client ===")
try:
    # Find user pool from outputs
    user_pool_id = None
    m2m_client_id = None
    cognito_domain = None
    for o in outputs:
        if o["OutputKey"] == "UserPoolId":
            user_pool_id = o["OutputValue"]
        elif o["OutputKey"] == "M2MClientId":
            m2m_client_id = o["OutputValue"]
        elif o["OutputKey"] == "CognitoDomain":
            cognito_domain = o["OutputValue"]

    print(f"  UserPoolId: {user_pool_id}")
    print(f"  M2MClientId: {m2m_client_id}")
    print(f"  CognitoDomain: {cognito_domain}")

    if user_pool_id and m2m_client_id:
        client_detail = cognito.describe_user_pool_client(
            UserPoolId=user_pool_id,
            ClientId=m2m_client_id,
        )
        upc = client_detail["UserPoolClient"]
        print(f"  ClientName: {upc.get('ClientName')}")
        print(f"  AllowedOAuthFlows: {upc.get('AllowedOAuthFlows')}")
        print(f"  AllowedOAuthScopes: {upc.get('AllowedOAuthScopes')}")
        has_secret = bool(upc.get("ClientSecret"))
        print(f"  HasClientSecret: {has_secret}")
except Exception as e:
    print(f"  Error: {e}")
