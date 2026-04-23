"""Store M2M OAuth credentials in Secrets Manager for the agent runtime."""

import json
import boto3

REGION = "us-east-1"
SECRET_NAME = "agentcore-demo/m2m-credentials"

# Get M2M client secret from Cognito
cf = boto3.client("cloudformation", region_name=REGION)
cognito = boto3.client("cognito-idp", region_name=REGION)

# Get values from Auth stack
resp = cf.describe_stacks(StackName="AgentCoreDemoAuth")
outputs = {o["OutputKey"]: o["OutputValue"] for o in resp["Stacks"][0]["Outputs"]}

user_pool_id = outputs["UserPoolId"]
m2m_client_id = outputs["M2MClientId"]
cognito_domain = outputs["CognitoDomain"]

# Get client secret
client_detail = cognito.describe_user_pool_client(
    UserPoolId=user_pool_id,
    ClientId=m2m_client_id,
)
client_secret = client_detail["UserPoolClient"]["ClientSecret"]

secret_value = {
    "client_id": m2m_client_id,
    "client_secret": client_secret,
    "cognito_domain": cognito_domain,
    "user_pool_id": user_pool_id,
}

print(f"client_id: {m2m_client_id}")
print(f"cognito_domain: {cognito_domain}")
print(f"client_secret: {client_secret[:8]}...")

# Store in Secrets Manager
sm = boto3.client("secretsmanager", region_name=REGION)
try:
    sm.create_secret(
        Name=SECRET_NAME,
        SecretString=json.dumps(secret_value),
        Description="M2M OAuth credentials for AgentCore Gateway",
    )
    print(f"\nCreated secret: {SECRET_NAME}")
except sm.exceptions.ResourceExistsException:
    sm.update_secret(
        SecretId=SECRET_NAME,
        SecretString=json.dumps(secret_value),
    )
    print(f"\nUpdated existing secret: {SECRET_NAME}")

print("Done!")
