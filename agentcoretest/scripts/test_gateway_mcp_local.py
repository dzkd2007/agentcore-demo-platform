"""Local test: connect to AgentCore Gateway via MCP with OAuth."""

import base64
import json
import boto3
import requests
from strands.tools.mcp.mcp_client import MCPClient
from mcp.client.streamable_http import streamablehttp_client

REGION = "us-east-1"
SECRET_NAME = "agentcore-demo/m2m-credentials"
GATEWAY_URL = "https://<GATEWAY_ID>.gateway.bedrock-agentcore.us-east-1.amazonaws.com/mcp"

# Step 1: Get OAuth credentials
print("Step 1: Get OAuth credentials from Secrets Manager")
sm = boto3.client("secretsmanager", region_name=REGION)
resp = sm.get_secret_value(SecretId=SECRET_NAME)
creds = json.loads(resp["SecretString"])
print(f"  client_id: {creds['client_id']}")

# Step 2: Get access token
print("\nStep 2: Get OAuth access token")
token_url = (
    f"https://{creds['cognito_domain']}.auth.{REGION}"
    f".amazoncognito.com/oauth2/token"
)
basic_auth = base64.b64encode(
    f"{creds['client_id']}:{creds['client_secret']}".encode()
).decode()
token_resp = requests.post(
    token_url,
    data=(
        "grant_type=client_credentials"
        "&scope=agentcore-gateway/tools.invoke"
    ),
    headers={
        "Content-Type": "application/x-www-form-urlencoded",
        "Authorization": f"Basic {basic_auth}",
    },
    timeout=10,
)
print(f"  Token status: {token_resp.status_code}")
if token_resp.status_code != 200:
    print(f"  Error: {token_resp.text}")
    exit(1)
access_token = token_resp.json()["access_token"]
print(f"  Token: {access_token[:30]}...")

# Step 3: Create MCPClient and list tools
print(f"\nStep 3: Connect to Gateway MCP: {GATEWAY_URL}")
mcp_client = MCPClient(
    lambda: streamablehttp_client(
        GATEWAY_URL,
        headers={"Authorization": f"Bearer {access_token}"},
    )
)

try:
    with mcp_client:
        tools = mcp_client.list_tools_sync()
        print(f"  Found {len(tools)} tools:")
        for t in tools:
            print(f"    - {t.tool_name}")
except Exception as e:
    print(f"  ERROR: {e}")
    import traceback
    traceback.print_exc()
