"""Get the CloudFront distribution URL for the web portal."""

import boto3

REGION = "us-east-1"
cf_client = boto3.client("cloudformation", region_name=REGION)

# Check Frontend stack outputs
print("=== Frontend Stack ===")
try:
    resp = cf_client.describe_stacks(StackName="AgentCoreDemoFrontend")
    for o in resp["Stacks"][0].get("Outputs", []):
        print(f"  {o['OutputKey']}: {o['OutputValue']}")
except Exception as e:
    print(f"  Error: {e}")
