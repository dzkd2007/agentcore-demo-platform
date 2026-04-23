"""Register 7 tool Lambda functions as Gateway targets (P1 fix)."""

import json
import boto3

REGION = "us-east-1"
GATEWAY_ID = "<GATEWAY_ID>"

lambda_client = boto3.client("lambda", region_name=REGION)
ac = boto3.client("bedrock-agentcore-control", region_name=REGION)

# Get tool Lambda ARNs
print("=== Tool Lambda ARNs ===")
tool_lambdas = {}
paginator = lambda_client.get_paginator("list_functions")
for page in paginator.paginate():
    for fn in page["Functions"]:
        name = fn["FunctionName"]
        if name.startswith("agentcore-demo-tool-"):
            short = name.replace("agentcore-demo-tool-", "").replace("-", "_")
            tool_lambdas[short] = fn["FunctionArn"]
            print(f"  {short}: {fn['FunctionArn']}")

TOOLS = [
    {
        "name": "query_products",
        "description": "查询商品列表，支持按名称和制造商搜索",
        "lambda_key": "query_products",
        "input_schema": {
            "type": "object",
            "properties": {
                "name": {"type": "string", "description": "商品名称关键词"},
                "manufacturer": {"type": "string", "description": "制造商名称"},
            },
        },
    },
    {
        "name": "get_product_detail",
        "description": "获取商品详细信息",
        "lambda_key": "get_product_detail",
        "input_schema": {
            "type": "object",
            "properties": {
                "product_id": {"type": "string", "description": "商品ID"},
            },
            "required": ["product_id"],
        },
    },
    {
        "name": "query_orders",
        "description": "查询订单，支持按订单号或用户名查询",
        "lambda_key": "query_orders",
        "input_schema": {
            "type": "object",
            "properties": {
                "order_id": {"type": "string", "description": "订单号"},
                "user_name": {"type": "string", "description": "用户名"},
            },
        },
    },
    {
        "name": "create_order",
        "description": "创建订单（会自动扣减库存）",
        "lambda_key": "create_order",
        "input_schema": {
            "type": "object",
            "properties": {
                "user_name": {"type": "string", "description": "用户名"},
                "items": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {
                            "product_id": {"type": "string"},
                            "quantity": {"type": "integer"},
                        },
                        "required": ["product_id", "quantity"],
                    },
                    "description": "订单商品列表",
                },
            },
            "required": ["user_name", "items"],
        },
    },
    {
        "name": "update_order_status",
        "description": "更新订单状态",
        "lambda_key": "update_order_status",
        "input_schema": {
            "type": "object",
            "properties": {
                "order_id": {"type": "string", "description": "订单号"},
                "status": {"type": "string", "description": "新状态"},
            },
            "required": ["order_id", "status"],
        },
    },
    {
        "name": "cancel_order",
        "description": "取消订单（会自动恢复库存）",
        "lambda_key": "cancel_order",
        "input_schema": {
            "type": "object",
            "properties": {
                "order_id": {"type": "string", "description": "订单号"},
            },
            "required": ["order_id"],
        },
    },
    {
        "name": "create_product",
        "description": "创建新商品条目",
        "lambda_key": "create_product",
        "input_schema": {
            "type": "object",
            "properties": {
                "name": {"type": "string", "description": "商品名称"},
                "manufacturer": {"type": "string", "description": "制造商"},
                "price": {"type": "number", "description": "价格"},
                "category": {"type": "string", "description": "分类"},
                "description": {"type": "string", "description": "描述"},
            },
            "required": ["name"],
        },
    },
]

# Register
print(f"\n=== Registering targets ===")
for tool in TOOLS:
    arn = tool_lambdas.get(tool["lambda_key"])
    if not arn:
        print(f"  {tool['name']}: Lambda not found, skipping")
        continue

    print(f"  {tool['name']} -> {arn}")
    target_name = tool["name"].replace("_", "-")
    try:
        resp = ac.create_gateway_target(
            gatewayIdentifier=GATEWAY_ID,
            name=target_name,
            description=tool["description"],
            targetConfiguration={
                "mcp": {
                    "lambda": {
                        "lambdaArn": arn,
                        "toolSchema": {
                            "inlinePayload": [
                                {
                                    "name": tool["name"],
                                    "description": tool["description"],
                                    "inputSchema": tool["input_schema"],
                                }
                            ]
                        },
                    }
                }
            },
            credentialProviderConfigurations=[
                {
                    "credentialProviderType": "GATEWAY_IAM_ROLE",
                }
            ],
        )
        print(f"    OK: {resp.get('status', '?')}")
    except Exception as e:
        print(f"    Error: {e}")

# Verify
print(f"\n=== Verify ===")
resp = ac.list_gateway_targets(gatewayIdentifier=GATEWAY_ID)
targets = resp.get("targets", [])
print(f"Total targets: {len(targets)}")
for t in targets:
    print(f"  {t.get('name', '?')}: {t.get('status', '?')}")
