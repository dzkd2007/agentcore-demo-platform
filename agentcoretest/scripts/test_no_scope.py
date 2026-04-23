"""Test Gateway with token without scope."""

import base64
import json
import requests
import boto3

sm = boto3.client("secretsmanager", region_name="us-east-1")
resp = sm.get_secret_value(SecretId="agentcore-demo/m2m-credentials")
creds = json.loads(resp["SecretString"])

token_url = f"https://{creds['cognito_domain']}.auth.us-east-1.amazoncognito.com/oauth2/token"
basic = base64.b64encode(f"{creds['client_id']}:{creds['client_secret']}".encode()).decode()

# Token WITHOUT scope
resp = requests.post(
    token_url,
    data="grant_type=client_credentials",
    headers={"Content-Type": "application/x-www-form-urlencoded", "Authorization": f"Basic {basic}"},
    timeout=10,
)
print(f"Token status: {resp.status_code}")
if resp.status_code != 200:
    print(f"Error: {resp.text}")
    exit(1)

token = resp.json()["access_token"]

# Decode
parts = token.split(".")
payload = parts[1] + "=" * (4 - len(parts[1]) % 4)
decoded = json.loads(base64.urlsafe_b64decode(payload))
print(f"scope: {decoded.get('scope', 'NONE')}")
print(f"client_id: {decoded.get('client_id')}")

# Test Gateway
gw_resp = requests.post(
    "https://<GATEWAY_ID>.gateway.bedrock-agentcore.us-east-1.amazonaws.com/mcp",
    json={"jsonrpc": "2.0", "method": "initialize", "id": 1, "params": {
        "protocolVersion": "2024-11-05",
        "capabilities": {},
        "clientInfo": {"name": "test", "version": "1.0"},
    }},
    headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
    timeout=30,
)
print(f"Gateway: {gw_resp.status_code}")
print(gw_resp.text[:300])
