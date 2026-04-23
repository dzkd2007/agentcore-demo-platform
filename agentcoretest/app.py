#!/usr/bin/env python3
"""CDK App entry point for AgentCore Demo Platform.

Deploys all infrastructure stacks to us-east-1 region.
Requirement 10.1: CDK_Stack SHALL use Python, deploy to us-east-1.
"""

import os
import aws_cdk as cdk

# Stack imports — uncomment as stacks are implemented
from cdk.network_stack import NetworkStack
from cdk.auth_stack import AuthStack
from cdk.data_stack import DataStack
from cdk.kb_stack import KbStack
from cdk.agent_stack import AgentStack
from cdk.api_stack import ApiStack
from cdk.frontend_stack import FrontendStack

app = cdk.App()

env = cdk.Environment(
    account=(
        app.node.try_get_context("account")
        or os.environ.get("CDK_DEFAULT_ACCOUNT")
    ),
    region="us-east-1",
)

# Stack instantiation — uncomment as stacks are implemented
network_stack = NetworkStack(app, "AgentCoreDemoNetwork", env=env)
auth_stack = AuthStack(app, "AgentCoreDemoAuth", env=env)
data_stack = DataStack(app, "AgentCoreDemoData", env=env)

# KbStack depends on DataStack — the inter-stack deployment gap gives
# AOSS data access policies time to propagate before index creation.
_prefix = "AgentCoreDemoData".lower().replace("-", "")
kb_stack = KbStack(
    app,
    "AgentCoreDemoKb",
    env=env,
    aoss_collection_arn=data_stack.aoss_collection_arn,
    aoss_collection_endpoint=data_stack.aoss_collection_endpoint,
    aoss_collection_name=f"{_prefix}-kb",
    kb_role=data_stack.kb_role,
    kb_docs_bucket=data_stack.kb_docs_bucket,
)
kb_stack.add_dependency(data_stack)

agent_stack = AgentStack(
    app,
    "AgentCoreDemoAgent",
    env=env,
    vpc=network_stack.vpc,
    user_pool=auth_stack.user_pool,
    user_pool_client=auth_stack.user_pool_client,
    m2m_client=auth_stack.m2m_client,
    agent_registry_table=data_stack.agent_registry_table,
    products_table=data_stack.products_table,
    orders_table=data_stack.orders_table,
    kb_docs_bucket=data_stack.kb_docs_bucket,
)
agent_stack.add_dependency(network_stack)
agent_stack.add_dependency(auth_stack)
agent_stack.add_dependency(data_stack)
api_stack = ApiStack(
    app,
    "AgentCoreDemoApi",
    env=env,
    vpc=network_stack.vpc,
    user_pool=auth_stack.user_pool,
    agent_registry_table=data_stack.agent_registry_table,
    products_table=data_stack.products_table,
    orders_table=data_stack.orders_table,
    kb_docs_bucket=data_stack.kb_docs_bucket,
    session_guardrail_table=data_stack.session_guardrail_table,
)
api_stack.add_dependency(network_stack)
api_stack.add_dependency(auth_stack)
api_stack.add_dependency(data_stack)
frontend_stack = FrontendStack(
    app,
    "AgentCoreDemoFrontend",
    env=env,
    frontend_bucket_name=data_stack.frontend_bucket.bucket_name,
    frontend_bucket_arn=data_stack.frontend_bucket.bucket_arn,
    api=api_stack.api,
)
frontend_stack.add_dependency(api_stack)
frontend_stack.add_dependency(data_stack)

app.synth()
