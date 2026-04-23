"""Decode JWT token to see claims."""

import base64
import json
import boto3
import requests

REGION = "us-east-1"
SECRET_NAME = "agentcore-demo/m2m-credentials"

sm = boto3.client("secretsmanager", region_name=REGION)
resp = sm.get_secret_value(SecretId=SECRET_NAME)
creds = json.loads(resp["SecretString"])

token_url = f"https://{creds['cognito_domain']}.auth.{REGION}.amazoncognito.com/oauth2/token"
basic_auth = base64.b64encode(
    f"{creds['client_id']}:{creds['client_secret']}".encode()
).decode()

resp = requests.post(
    token_url,
    data="grant_type=client_credentials&scope=agentcore-gateway/tools.invoke",
    headers={
        "Content-Type": "application/x-www-form-urlencoded",
        "Authorization": f"Basic {basic_auth}",
    },
)
token = resp.json()["access_token"]

# Decode JWT payload (no verification)
parts = token.split(".")
payload = parts[1]
# Add padding
payload += "=" * (4 - len(payload) % 4)
decoded = json.loads(base64.urlsafe_b64decode(payload))
print(json.dumps(decoded, indent=2))
