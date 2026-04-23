"""Test OAuth token + Gateway MCP connection locally."""

import base64
import json
import requests
import boto3

REGION = "us-east-1"
SECRET_NAME = "agentcore-demo/m2m-credentials"
GATEWAY_URL = "https://<GATEWAY_ID>.gateway.bedrock-agentcore.us-east-1.amazonaws.com/mcp"

# Get credentials
sm = boto3.client("secretsmanager", region_name=REGION)
resp = sm.get_secret_value(SecretId=SECRET_NAME)
creds = json.loads(resp["SecretString"])
print(f"client_id: {creds['client_id']}")
print(f"cognito_domain: {creds['cognito_domain']}")

# Get token with scope
token_url = f"https://{creds['cognito_domain']}.auth.{REGION}.amazoncognito.com/oauth2/token"
basic_auth = base64.b64encode(
    f"{creds['client_id']}:{creds['client_secret']}".encode()
).decode()

print(f"\nRequesting token from: {token_url}")
resp = requests.post(
    token_url,
    data="grant_type=client_credentials&scope=agentcore-gateway/tools.invoke",
    headers={
        "Content-Type": "application/x-www-form-urlencoded",
        "Authorization": f"Basic {basic_auth}",
    },
    timeout=10,
)
print(f"Token response status: {resp.status_code}")
if resp.status_code != 200:
    print(f"Token error: {resp.text}")
    exit(1)

token = resp.json()["access_token"]
print(f"Token obtained (first 20 chars): {token[:20]}...")

# Test Gateway MCP endpoint
print(f"\nTesting Gateway: {GATEWAY_URL}")
mcp_resp = requests.post(
    GATEWAY_URL,
    json={"jsonrpc": "2.0", "method": "initialize", "id": 1, "params": {
        "protocolVersion": "2024-11-05",
        "capabilities": {},
        "clientInfo": {"name": "test", "version": "1.0"},
    }},
    headers={
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json",
    },
    timeout=30,
)
print(f"Gateway response status: {mcp_resp.status_code}")
print(f"Gateway response: {mcp_resp.text[:500]}")
