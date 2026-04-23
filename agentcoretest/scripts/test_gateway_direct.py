"""Direct test using the reference code pattern."""

import requests
import json
import boto3

REGION = "us-east-1"
SECRET_NAME = "agentcore-demo/m2m-credentials"

sm = boto3.client("secretsmanager", region_name=REGION)
resp = sm.get_secret_value(SecretId=SECRET_NAME)
creds = json.loads(resp["SecretString"])

CLIENT_ID = creds["client_id"]
CLIENT_SECRET = creds["client_secret"]
TOKEN_URL = f"https://{creds['cognito_domain']}.auth.{REGION}.amazoncognito.com/oauth2/token"
GATEWAY_URL = "https://<GATEWAY_ID>.gateway.bedrock-agentcore.us-east-1.amazonaws.com/mcp"

def fetch_access_token(client_id, client_secret, token_url):
    response = requests.post(
        token_url,
        data="grant_type=client_credentials&client_id={client_id}&client_secret={client_secret}".format(
            client_id=client_id, client_secret=client_secret
        ),
        headers={"Content-Type": "application/x-www-form-urlencoded"},
    )
    print(f"Token status: {response.status_code}")
    return response.json()["access_token"]

def list_tools(gateway_url, access_token):
    headers = {
        "Content-Type": "application/json",
        "Authorization": f"Bearer {access_token}",
    }
    payload = {
        "jsonrpc": "2.0",
        "id": "list-tools-request",
        "method": "tools/list",
    }
    response = requests.post(gateway_url, headers=headers, json=payload)
    print(f"Gateway status: {response.status_code}")
    return response.json()

access_token = fetch_access_token(CLIENT_ID, CLIENT_SECRET, TOKEN_URL)
print(f"Token: {access_token[:30]}...")
tools = list_tools(GATEWAY_URL, access_token)
print(json.dumps(tools, indent=2))
