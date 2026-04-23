"""Add Secrets Manager read permission to the new Runtime's IAM role."""

import json
import boto3

REGION = "us-east-1"
# The role created by agentcore deploy
ROLE_NAME = "<RUNTIME_ROLE>"

iam = boto3.client("iam", region_name=REGION)

policy_doc = {
    "Version": "2012-10-17",
    "Statement": [
        {
            "Sid": "SecretsManagerRead",
            "Effect": "Allow",
            "Action": ["secretsmanager:GetSecretValue"],
            "Resource": "*",
        }
    ],
}

try:
    iam.put_role_policy(
        RoleName=ROLE_NAME,
        PolicyName="SecretsManagerAccess",
        PolicyDocument=json.dumps(policy_doc),
    )
    print(f"Added SecretsManager policy to {ROLE_NAME}")
except Exception as e:
    print(f"Error: {e}")
