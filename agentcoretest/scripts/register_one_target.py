"""Register one target and print full response."""

import boto3
import json

REGION = "us-east-1"
GATEWAY_ID = "<GATEWAY_ID>"
LAMBDA_ARN = "arn:aws:lambda:us-east-1:<ACCOUNT_ID>:function:agentcore-demo-tool-query-products"

ac = boto3.client("bedrock-agentcore-control", region_name=REGION)

try:
    resp = ac.create_gateway_target(
        gatewayIdentifier=GATEWAY_ID,
        name="queryproducts",
        description="Query products",
        targetConfiguration={
            "mcp": {
                "lambda": {
                    "lambdaArn": LAMBDA_ARN,
                    "toolSchema": {
                        "inlinePayload": [
                            {
                                "name": "query_products",
                                "description": "Query products by name or manufacturer",
                                "inputSchema": {
                                    "type": "object",
                                    "properties": {
                                        "name": {
                                            "type": "string",
                                            "description": "Product name keyword",
                                        },
                                    },
                                },
                            }
                        ]
                    },
                }
            }
        },
        credentialProviderConfigurations=[
            {"credentialProviderType": "GATEWAY_IAM_ROLE"}
        ],
    )
    # Remove ResponseMetadata for cleaner output
    resp.pop("ResponseMetadata", None)
    print(json.dumps(resp, indent=2, default=str))
except Exception as e:
    print(f"Error: {e}")
