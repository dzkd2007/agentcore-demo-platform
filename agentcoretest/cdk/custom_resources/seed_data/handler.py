"""Seed data Lambda handler for CDK Custom Resource.

Populates DynamoDB tables with mock product and agent data,
and uploads demo documents to S3 knowledge base bucket.

Only runs on CloudFormation CREATE events.

Requirements:
  4.7:  Pre-populate mock digital/3C products into products table
  11.2: Pre-populate 3 built-in Agent metadata into agent_registry table
  3.7:  Pre-populate demo documents into S3 KB docs bucket
"""

import json
import logging
import os
import uuid
from datetime import datetime, timezone

import boto3
from botocore.exceptions import ClientError

logger = logging.getLogger()
logger.setLevel(logging.INFO)

dynamodb = boto3.resource("dynamodb")
s3 = boto3.client("s3")


def handler(event, context):
    """CloudFormation Custom Resource handler."""
    request_type = event.get("RequestType", "")
    logger.info("Received event: RequestType=%s", request_type)

    try:
        if request_type == "Create":
            seed_products()
            seed_agent_registry()
            seed_kb_documents()
            send_response(event, context, "SUCCESS", {"Message": "Seed data created"})
        else:
            # UPDATE / DELETE — nothing to do
            send_response(event, context, "SUCCESS", {"Message": f"No-op for {request_type}"})
    except Exception as e:
        logger.error("Seed data failed: %s", e, exc_info=True)
        send_response(event, context, "FAILED", {"Message": str(e)})


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _product_id() -> str:
    return f"PROD-{uuid.uuid4().hex[:8]}"


# ---------------------------------------------------------------------------
# Mock products (Req 4.7)
# ---------------------------------------------------------------------------

MOCK_PRODUCTS = [
    {
        "product_id": _product_id(),
        "name": "iPhone 16 Pro",
        "manufacturer": "Apple",
        "price": 8999,
        "stock": 50,
        "specs": {
            "屏幕": "6.7寸 OLED",
            "存储": "256GB",
            "芯片": "A18 Pro",
            "颜色": "沙漠钛金属",
        },
        "category": "手机",
        "description": "Apple iPhone 16 Pro，搭载 A18 Pro 芯片，6.7 寸超视网膜 XDR 显示屏",
        "source": "mock",
        "source_url": "",
        "image_url": "",
        "created_at": _now_iso(),
    },
    {
        "product_id": _product_id(),
        "name": "Galaxy S25 Ultra",
        "manufacturer": "Samsung",
        "price": 9999,
        "stock": 35,
        "specs": {
            "屏幕": "6.9寸 Dynamic AMOLED 2X",
            "存储": "512GB",
            "芯片": "Snapdragon 8 Elite",
            "颜色": "钛灰色",
        },
        "category": "手机",
        "description": "Samsung Galaxy S25 Ultra，旗舰级 AI 手机，S Pen 内置",
        "source": "mock",
        "source_url": "",
        "image_url": "",
        "created_at": _now_iso(),
    },
    {
        "product_id": _product_id(),
        "name": "AirPods Pro 3",
        "manufacturer": "Apple",
        "price": 1899,
        "stock": 100,
        "specs": {
            "芯片": "H3",
            "降噪": "主动降噪",
            "续航": "6小时（ANC 开启）",
            "接口": "USB-C",
        },
        "category": "耳机",
        "description": "Apple AirPods Pro 第三代，H3 芯片，自适应音频",
        "source": "mock",
        "source_url": "",
        "image_url": "",
        "created_at": _now_iso(),
    },
    {
        "product_id": _product_id(),
        "name": "ThinkPad X1 Carbon",
        "manufacturer": "Lenovo",
        "price": 12999,
        "stock": 20,
        "specs": {
            "屏幕": "14寸 2.8K OLED",
            "处理器": "Intel Core Ultra 7 155H",
            "内存": "32GB LPDDR5x",
            "存储": "1TB SSD",
        },
        "category": "笔记本",
        "description": "Lenovo ThinkPad X1 Carbon Gen 12，商务旗舰轻薄本",
        "source": "mock",
        "source_url": "",
        "image_url": "",
        "created_at": _now_iso(),
    },
    {
        "product_id": _product_id(),
        "name": "iPad Air M3",
        "manufacturer": "Apple",
        "price": 4799,
        "stock": 40,
        "specs": {
            "屏幕": "11寸 Liquid Retina",
            "芯片": "M3",
            "存储": "128GB",
            "颜色": "星光色",
        },
        "category": "平板",
        "description": "Apple iPad Air M3，轻薄高性能平板电脑",
        "source": "mock",
        "source_url": "",
        "image_url": "",
        "created_at": _now_iso(),
    },
    {
        "product_id": _product_id(),
        "name": "65W GaN 充电器",
        "manufacturer": "Anker",
        "price": 199,
        "stock": 200,
        "specs": {
            "功率": "65W",
            "接口": "USB-C x2 + USB-A x1",
            "技术": "GaN III",
            "重量": "120g",
        },
        "category": "配件",
        "description": "Anker 65W GaN 氮化镓快充充电器，三口输出",
        "source": "mock",
        "source_url": "",
        "image_url": "",
        "created_at": _now_iso(),
    },
]


def seed_products():
    """Write mock products to DynamoDB products table."""
    table_name = os.environ["PRODUCTS_TABLE_NAME"]
    table = dynamodb.Table(table_name)

    with table.batch_writer() as batch:
        for product in MOCK_PRODUCTS:
            # Convert price/stock to Decimal for DynamoDB
            item = {**product, "price": product["price"], "stock": product["stock"]}
            batch.put_item(Item=item)

    logger.info("Seeded %d products into %s", len(MOCK_PRODUCTS), table_name)


# ---------------------------------------------------------------------------
# Built-in Agent registry entries (Req 11.2)
# ---------------------------------------------------------------------------

BUILTIN_AGENTS = [
    {
        "agent_id": "knowledge-chat-agent",
        "name": "Knowledge Chat Agent",
        "description": "知识库聊天 Agent，支持普通聊天、RAG 知识库检索和文档上传导入",
        "endpoint": "placeholder://agentcore-runtime/knowledge-chat-agent",
        "agent_type": "built-in",
        "status": "active",
        "gateway_id": "",
        "created_at": _now_iso(),
        "updated_at": _now_iso(),
    },
    {
        "agent_id": "ecommerce-order-agent",
        "name": "E-Commerce Order Agent",
        "description": "电商订单处理 Agent，通过 MCP 协议连接 AgentCore Gateway，提供商品查询和订单管理",
        "endpoint": "placeholder://agentcore-runtime/ecommerce-order-agent",
        "agent_type": "built-in",
        "status": "active",
        "gateway_id": "",
        "created_at": _now_iso(),
        "updated_at": _now_iso(),
    },
    {
        "agent_id": "agent-builder",
        "name": "Agent Builder",
        "description": "Agent 构建器，A2A Orchestrator，协调五个子 Agent 自动生成并部署新 Agent",
        "endpoint": "placeholder://agentcore-runtime/agent-builder",
        "agent_type": "built-in",
        "status": "active",
        "gateway_id": "",
        "created_at": _now_iso(),
        "updated_at": _now_iso(),
    },
]


def seed_agent_registry():
    """Write built-in Agent metadata to agent_registry table."""
    table_name = os.environ["AGENT_REGISTRY_TABLE_NAME"]
    table = dynamodb.Table(table_name)

    with table.batch_writer() as batch:
        for agent in BUILTIN_AGENTS:
            batch.put_item(Item=agent)

    logger.info("Seeded %d agents into %s", len(BUILTIN_AGENTS), table_name)


# ---------------------------------------------------------------------------
# Demo KB documents (Req 3.7)
# ---------------------------------------------------------------------------

DEMO_DOCUMENT = """# AgentCore Demo Platform 知识库

## 平台简介

AgentCore Demo Platform 是一个基于 AWS Bedrock AgentCore 的全无服务器演示平台。
平台通过 Web Portal 展示三个核心 Agent 的能力：

1. **Knowledge Chat Agent** — 知识库聊天 Agent，支持普通聊天、RAG 知识库检索和文档上传
2. **E-Commerce Order Agent** — 电商订单处理 Agent，支持商品查询、订单管理、网页浏览
3. **Agent Builder** — Agent 构建器，通过 A2A 协议协调子 Agent 自动生成并部署新 Agent

## 技术架构

- 前端：React + Vite + Ant Design，托管在 S3 + CloudFront
- 后端：Lambda Gateway 层，通过 A2A 协议与 AgentCore Runtime 通信
- Agent SDK：Strands Agents SDK (Python)
- 模型：Claude Sonnet 4 via Amazon Bedrock
- 认证：Amazon Cognito
- 数据存储：DynamoDB + S3 + OpenSearch Serverless

## 核心功能

### 知识库检索 (RAG)
用户可以上传文档到知识库，Agent 会基于知识库内容回答问题。
支持 PDF、Markdown、TXT 等格式。

### 电商订单管理
支持商品查询、创建订单、取消订单等操作。
Agent 还可以通过 AgentCore Browser 浏览电商网站搜索商品信息。

### Agent 自动构建
用户描述需求后，Agent Builder 会自动生成 Agent 代码并部署到 AgentCore Runtime。
整个过程由五个子 Agent 协作完成：需求分析、代码生成、Tool 设计、代码审查、部署执行。

### Policy 管理
支持通过 Cedar 语言编写细粒度访问控制策略。
可以限制特定用户的操作权限、设置订单金额上限等。

### Guardrail 管理
支持创建和管理 Bedrock Guardrails，按 session 粒度绑定不同的内容过滤策略。

### 评估与监控
支持 Online 和 On-demand 两种评估模式，实时监控 Agent 运行指标和日志。
"""


def seed_kb_documents():
    """Upload demo document to S3 knowledge base bucket."""
    bucket_name = os.environ["KB_DOCS_BUCKET_NAME"]

    s3.put_object(
        Bucket=bucket_name,
        Key="demo/agentcore-demo-platform-guide.md",
        Body=DEMO_DOCUMENT.encode("utf-8"),
        ContentType="text/markdown; charset=utf-8",
    )

    logger.info("Uploaded demo document to s3://%s/demo/", bucket_name)


# ---------------------------------------------------------------------------
# CloudFormation Custom Resource response helper
# ---------------------------------------------------------------------------

def send_response(event, context, status, data):
    """Send response to CloudFormation via pre-signed S3 URL."""
    import urllib.request

    body = json.dumps({
        "Status": status,
        "Reason": f"See CloudWatch Log Stream: {context.log_stream_name}",
        "PhysicalResourceId": context.log_stream_name,
        "StackId": event["StackId"],
        "RequestId": event["RequestId"],
        "LogicalResourceId": event["LogicalResourceId"],
        "Data": data,
    })

    req = urllib.request.Request(
        event["ResponseURL"],
        data=body.encode("utf-8"),
        headers={"Content-Type": ""},
        method="PUT",
    )
    urllib.request.urlopen(req)
    logger.info("Sent %s response to CloudFormation", status)
