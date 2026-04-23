"""Test Gateway MCP with different token request formats."""

import base64
import json
import boto3
import requests

REGION = "us-east-1"
SECRET_NAME = "agentcore-demo/m2m-credentials"
GATEWAY_URL = "https://<GATEWAY_ID>.gateway.bedrock-agentcore.us-east-1.amazonaws.com/mcp"

sm = boto3.client("secretsmanager", region_name=REGION)
resp = sm.get_secret_value(SecretId=SECRET_NAME)
creds = json.loads(resp["SecretString"])

token_url = f"https://{creds['cognito_domain']}.auth.{REGION}.amazoncognito.com/oauth2/token"

# Method 1: client_id + client_secret in body (like reference code)
print("=== Method 1: credentials in body ===")
r1 = requests.post(
    token_url,
    data=f"grant_type=client_credentials&client_id={creds['client_id']}&client_secret={creds['client_secret']}",
    headers={"Content-Type": "application/x-www-form-urlencoded"},
    timeout=10,
)
print(f"  Status: {r1.status_code}")
if r1.status_code == 200:
    t1 = r1.json()["access_token"]
    # Decode
    parts = t1.split(".")
    payload = parts[1] + "=" * (4 - len(parts[1]) % 4)
    d1 = json.loads(base64.urlsafe_b64decode(payload))
    print(f"  scope: {d1.get('scope')}")
    print(f"  client_id: {d1.get('client_id')}")
    print(f"  aud: {d1.get('aud', 'NONE')}")

    # Test Gateway
    gr1 = requests.post(
        GATEWAY_URL,
        json={"jsonrpc": "2.0", "method": "initialize", "id": 1, "params": {
            "protocolVersion": "2024-11-05",
            "capabilities": {},
            "clientInfo": {"name": "test", "version": "1.0"},
        }},
        headers={"Authorization": f"Bearer {t1}", "Content-Type": "application/json"},
        timeout=30,
    )
    print(f"  Gateway: {gr1.status_code} {gr1.text[:200]}")
else:
    print(f"  Error: {r1.text}")

# Method 2: Basic Auth + scope
print("\n=== Method 2: Basic Auth + scope ===")
basic = base64.b64encode(f"{creds['client_id']}:{creds['client_secret']}".encode()).decode()
r2 = requests.post(
    token_url,
    data="grant_type=client_credentials&scope=agentcore-gateway/tools.invoke",
    headers={
        "Content-Type": "application/x-www-form-urlencoded",
        "Authorization": f"Basic {basic}",
    },
    timeout=10,
)
print(f"  Status: {r2.status_code}")
if r2.status_code == 200:
    t2 = r2.json()["access_token"]
    parts = t2.split(".")
    payload = parts[1] + "=" * (4 - len(parts[1]) % 4)
    d2 = json.loads(base64.urlsafe_b64decode(payload))
    print(f"  scope: {d2.get('scope')}")
    print(f"  client_id: {d2.get('client_id')}")
    print(f"  aud: {d2.get('aud', 'NONE')}")

    gr2 = requests.post(
        GATEWAY_URL,
        json={"jsonrpc": "2.0", "method": "initialize", "id": 1, "params": {
            "protocolVersion": "2024-11-05",
            "capabilities": {},
            "clientInfo": {"name": "test", "version": "1.0"},
        }},
        headers={"Authorization": f"Bearer {t2}", "Content-Type": "application/json"},
        timeout=30,
    )
    print(f"  Gateway: {gr2.status_code} {gr2.text[:200]}")

# Method 3: No scope at all
print("\n=== Method 3: Basic Auth, no scope ===")
r3 = requests.post(
    token_url,
    data="grant_type=client_credentials",
    headers={
        "Content-Type": "application/x-www-form-urlencoded",
        "Authorization": f"Basic {basic}",
    },
    timeout=10,
)
print(f"  Status: {r3.status_code}")
if r3.status_code == 200:
    t3 = r3.json()["access_token"]
    parts = t3.split(".")
    payload = parts[1] + "=" * (4 - len(parts[1]) % 4)
    d3 = json.loads(base64.urlsafe_b64decode(payload))
    print(f"  scope: {d3.get('scope')}")

    gr3 = requests.post(
        GATEWAY_URL,
        json={"jsonrpc": "2.0", "method": "initialize", "id": 1, "params": {
            "protocolVersion": "2024-11-05",
            "capabilities": {},
            "clientInfo": {"name": "test", "version": "1.0"},
        }},
        headers={"Authorization": f"Bearer {t3}", "Content-Type": "application/json"},
        timeout=30,
    )
    print(f"  Gateway: {gr3.status_code} {gr3.text[:200]}")
else:
    print(f"  Error: {r3.text}")
