"""ApiStack - API Gateway, Lambda Gateway, and route configuration.

Creates a Regional API Gateway with WAF, Cognito Authorizer, and deploys
the Lambda Gateway function into VPC private subnets with least-privilege IAM.

Requirements:
  9.2:  API Gateway uses Cognito Authorizer for all API requests
  9.7:  CloudFront as only public entry; API Gateway Regional + WAF
  9.8:  All Lambda functions deployed in VPC private subnets
  10.4: Least-privilege IAM Roles for all Lambda functions
"""

import os

from constructs import Construct
import aws_cdk as cdk
from aws_cdk import (
    aws_apigateway as apigw,
    aws_cognito as cognito,
    aws_dynamodb as dynamodb,
    aws_ec2 as ec2,
    aws_iam as iam,
    aws_lambda as _lambda,
    aws_s3 as s3,
    aws_wafv2 as wafv2,
)


class ApiStack(cdk.Stack):
    """API Gateway + Lambda Gateway for AgentCore Demo Platform."""

    def __init__(
        self,
        scope: Construct,
        construct_id: str,
        *,
        vpc: ec2.IVpc,
        user_pool: cognito.IUserPool,
        agent_registry_table: dynamodb.ITable,
        products_table: dynamodb.ITable,
        orders_table: dynamodb.ITable,
        kb_docs_bucket: s3.IBucket,
        session_guardrail_table: dynamodb.ITable,
        **kwargs,
    ) -> None:
        super().__init__(scope, construct_id, **kwargs)

        # ------------------------------------------------------------------
        # Lambda Gateway function (Req 9.8 - VPC private subnets)
        # ------------------------------------------------------------------
        self._lambda_gateway = _lambda.Function(
            self,
            "LambdaGateway",
            function_name="agentcore-demo-lambda-gateway",
            runtime=_lambda.Runtime.PYTHON_3_12,
            handler="backend.lambda_gateway.handler.handler",
            code=_lambda.Code.from_asset(
                os.path.join(os.path.dirname(__file__), ".."),
                exclude=[
                    "cdk.out",
                    ".venv",
                    ".git",
                    "frontend",
                    "node_modules",
                    "__pycache__",
                    "*.pyc",
                    "tests",
                ],
            ),
            timeout=cdk.Duration.seconds(60),
            memory_size=512,
            vpc=vpc,
            vpc_subnets=ec2.SubnetSelection(
                subnet_type=ec2.SubnetType.PRIVATE_WITH_EGRESS,
            ),
            environment={
                "AGENT_REGISTRY_TABLE_NAME": agent_registry_table.table_name,
                "PRODUCTS_TABLE_NAME": products_table.table_name,
                "ORDERS_TABLE_NAME": orders_table.table_name,
                "KB_DOCS_BUCKET_NAME": kb_docs_bucket.bucket_name,
                "SESSION_BINDING_TABLE_NAME": session_guardrail_table.table_name,
                "MEMORY_AGENT_ID": "<MEMORY_ID>",
            },
        )

        # ------------------------------------------------------------------
        # Tool Lambda functions (Req 4.6, 9.8, 10.4)
        # Each tool gets its own Lambda in VPC private subnets with
        # least-privilege IAM.  web_browser is an AgentCore Browser
        # built-in and does not need a custom Lambda.
        # ------------------------------------------------------------------
        tool_lambda_code = _lambda.Code.from_asset(
            os.path.join(os.path.dirname(__file__), ".."),
            exclude=[
                "cdk.out", ".venv", ".git", "frontend",
                "node_modules", "__pycache__", "*.pyc", "tests",
            ],
        )
        tool_vpc_subnets = ec2.SubnetSelection(
            subnet_type=ec2.SubnetType.PRIVATE_WITH_EGRESS,
        )

        # --- query_products ---
        self._tool_query_products = _lambda.Function(
            self, "ToolQueryProducts",
            function_name="agentcore-demo-tool-query-products",
            runtime=_lambda.Runtime.PYTHON_3_12,
            handler="backend.tool_lambdas.query_products.handler",
            code=tool_lambda_code,
            timeout=cdk.Duration.seconds(30),
            memory_size=256,
            vpc=vpc, vpc_subnets=tool_vpc_subnets,
            environment={
                "PRODUCTS_TABLE_NAME": products_table.table_name,
            },
        )
        products_table.grant_read_data(self._tool_query_products)

        # --- get_product_detail ---
        self._tool_get_product_detail = _lambda.Function(
            self, "ToolGetProductDetail",
            function_name="agentcore-demo-tool-get-product-detail",
            runtime=_lambda.Runtime.PYTHON_3_12,
            handler="backend.tool_lambdas.get_product_detail.handler",
            code=tool_lambda_code,
            timeout=cdk.Duration.seconds(30),
            memory_size=256,
            vpc=vpc, vpc_subnets=tool_vpc_subnets,
            environment={
                "PRODUCTS_TABLE_NAME": products_table.table_name,
            },
        )
        products_table.grant_read_data(self._tool_get_product_detail)

        # --- query_orders ---
        self._tool_query_orders = _lambda.Function(
            self, "ToolQueryOrders",
            function_name="agentcore-demo-tool-query-orders",
            runtime=_lambda.Runtime.PYTHON_3_12,
            handler="backend.tool_lambdas.query_orders.handler",
            code=tool_lambda_code,
            timeout=cdk.Duration.seconds(30),
            memory_size=256,
            vpc=vpc, vpc_subnets=tool_vpc_subnets,
            environment={
                "ORDERS_TABLE_NAME": orders_table.table_name,
            },
        )
        orders_table.grant_read_data(self._tool_query_orders)

        # --- create_order ---
        self._tool_create_order = _lambda.Function(
            self, "ToolCreateOrder",
            function_name="agentcore-demo-tool-create-order",
            runtime=_lambda.Runtime.PYTHON_3_12,
            handler="backend.tool_lambdas.create_order.handler",
            code=tool_lambda_code,
            timeout=cdk.Duration.seconds(30),
            memory_size=256,
            vpc=vpc, vpc_subnets=tool_vpc_subnets,
            environment={
                "PRODUCTS_TABLE_NAME": products_table.table_name,
                "ORDERS_TABLE_NAME": orders_table.table_name,
            },
        )
        products_table.grant_read_write_data(self._tool_create_order)
        orders_table.grant_read_write_data(self._tool_create_order)

        # --- update_order_status ---
        self._tool_update_order_status = _lambda.Function(
            self, "ToolUpdateOrderStatus",
            function_name="agentcore-demo-tool-update-order-status",
            runtime=_lambda.Runtime.PYTHON_3_12,
            handler="backend.tool_lambdas.update_order_status.handler",
            code=tool_lambda_code,
            timeout=cdk.Duration.seconds(30),
            memory_size=256,
            vpc=vpc, vpc_subnets=tool_vpc_subnets,
            environment={
                "ORDERS_TABLE_NAME": orders_table.table_name,
            },
        )
        orders_table.grant_read_write_data(self._tool_update_order_status)

        # --- cancel_order ---
        self._tool_cancel_order = _lambda.Function(
            self, "ToolCancelOrder",
            function_name="agentcore-demo-tool-cancel-order",
            runtime=_lambda.Runtime.PYTHON_3_12,
            handler="backend.tool_lambdas.cancel_order.handler",
            code=tool_lambda_code,
            timeout=cdk.Duration.seconds(30),
            memory_size=256,
            vpc=vpc, vpc_subnets=tool_vpc_subnets,
            environment={
                "PRODUCTS_TABLE_NAME": products_table.table_name,
                "ORDERS_TABLE_NAME": orders_table.table_name,
            },
        )
        products_table.grant_read_write_data(self._tool_cancel_order)
        orders_table.grant_read_write_data(self._tool_cancel_order)

        # --- create_product ---
        self._tool_create_product = _lambda.Function(
            self, "ToolCreateProduct",
            function_name="agentcore-demo-tool-create-product",
            runtime=_lambda.Runtime.PYTHON_3_12,
            handler="backend.tool_lambdas.create_product.handler",
            code=tool_lambda_code,
            timeout=cdk.Duration.seconds(30),
            memory_size=256,
            vpc=vpc, vpc_subnets=tool_vpc_subnets,
            environment={
                "PRODUCTS_TABLE_NAME": products_table.table_name,
            },
        )
        products_table.grant_read_write_data(self._tool_create_product)

        # ------------------------------------------------------------------
        # IAM - least-privilege for Lambda Gateway (Req 10.4)
        # ------------------------------------------------------------------
        agent_registry_table.grant_read_data(self._lambda_gateway)
        products_table.grant_read_write_data(self._lambda_gateway)
        orders_table.grant_read_write_data(self._lambda_gateway)
        kb_docs_bucket.grant_read_write(self._lambda_gateway)
        session_guardrail_table.grant_read_write_data(self._lambda_gateway)

        # Bedrock / AgentCore permissions (invoke agents, memory, guardrails)
        self._lambda_gateway.add_to_role_policy(
            iam.PolicyStatement(
                sid="BedrockAndGuardrails",
                actions=[
                    "bedrock:InvokeAgent",
                    "bedrock:InvokeModel",
                    "bedrock:Retrieve",
                    "bedrock:GetGuardrail",
                    "bedrock:ListGuardrails",
                    "bedrock:CreateGuardrail",
                    "bedrock:UpdateGuardrail",
                    "bedrock:DeleteGuardrail",
                    "bedrock:ApplyGuardrail",
                ],
                resources=["*"],
            )
        )

        # AgentCore Memory API (bedrock-agentcore service)
        self._lambda_gateway.add_to_role_policy(
            iam.PolicyStatement(
                sid="AgentCoreMemory",
                actions=[
                    "bedrock-agentcore:ListEvents",
                    "bedrock-agentcore:GetEvent",
                    "bedrock-agentcore:CreateEvent",
                    "bedrock-agentcore:DeleteEvent",
                    "bedrock-agentcore:RetrieveMemoryRecords",
                    "bedrock-agentcore:ListMemoryRecords",
                    "bedrock-agentcore:DeleteMemoryRecord",
                    "bedrock-agentcore:GetMemory",
                    "bedrock-agentcore:ListMemories",
                ],
                resources=["*"],
            )
        )

        # AgentCore Policy API (policy CRUD + NL generation)
        self._lambda_gateway.add_to_role_policy(
            iam.PolicyStatement(
                sid="AgentCorePolicy",
                actions=[
                    "bedrock-agentcore:CreatePolicy",
                    "bedrock-agentcore:UpdatePolicy",
                    "bedrock-agentcore:DeletePolicy",
                    "bedrock-agentcore:GetPolicy",
                    "bedrock-agentcore:ListPolicies",
                    "bedrock-agentcore:StartPolicyGeneration",
                    "bedrock-agentcore:GetPolicyGeneration",
                    "bedrock-agentcore:ListPolicyGenerations",
                    "bedrock-agentcore:ListPolicyGenerationAssets",
                ],
                resources=["*"],
            )
        )

        # AgentCore Evaluations API
        self._lambda_gateway.add_to_role_policy(
            iam.PolicyStatement(
                sid="AgentCoreEvaluations",
                actions=[
                    "bedrock-agentcore:CreateOnlineEvaluationConfig",
                    "bedrock-agentcore:UpdateOnlineEvaluationConfig",
                    "bedrock-agentcore:DeleteOnlineEvaluationConfig",
                    "bedrock-agentcore:GetOnlineEvaluationConfig",
                    "bedrock-agentcore:ListOnlineEvaluationConfigs",
                    "bedrock-agentcore:Evaluate",
                    "bedrock-agentcore:CreateEvaluator",
                    "bedrock-agentcore:GetEvaluator",
                    "bedrock-agentcore:ListEvaluators",
                ],
                resources=["*"],
            )
        )

        # AgentCore Runtime - invoke agents via A2A
        self._lambda_gateway.add_to_role_policy(
            iam.PolicyStatement(
                sid="AgentCoreRuntimeInvoke",
                actions=[
                    "bedrock-agentcore:InvokeAgentRuntime",
                    "bedrock-agentcore:GetAgentRuntime",
                    "bedrock-agentcore:ListAgentRuntimes",
                    "bedrock-agentcore:GetAgentRuntimeEndpoint",
                    "bedrock-agentcore:ListAgentRuntimeEndpoints",
                ],
                resources=["*"],
            )
        )

        # AgentCore Gateway - invoke for deploy route
        self._lambda_gateway.add_to_role_policy(
            iam.PolicyStatement(
                sid="AgentCoreGateway",
                actions=[
                    "bedrock-agentcore:GetGateway",
                    "bedrock-agentcore:ListGateways",
                    "bedrock-agentcore:InvokeGateway",
                ],
                resources=["*"],
            )
        )

        # CloudWatch read access for monitoring APIs (metrics + Logs Insights)
        self._lambda_gateway.add_to_role_policy(
            iam.PolicyStatement(
                sid="CloudWatchMonitoring",
                actions=[
                    "cloudwatch:GetMetricData",
                    "cloudwatch:GetMetricStatistics",
                    "cloudwatch:ListMetrics",
                    "logs:StartQuery",
                    "logs:GetQueryResults",
                    "logs:StopQuery",
                    "logs:FilterLogEvents",
                    "logs:GetLogEvents",
                    "logs:DescribeLogGroups",
                    "logs:DescribeLogStreams",
                ],
                resources=["*"],
            )
        )

        # X-Ray read access for trace queries
        self._lambda_gateway.add_to_role_policy(
            iam.PolicyStatement(
                sid="XRayTraceRead",
                actions=[
                    "xray:GetTraceSummaries",
                    "xray:BatchGetTraces",
                    "xray:GetTraceGraph",
                    "xray:GetServiceGraph",
                ],
                resources=["*"],
            )
        )

        # ------------------------------------------------------------------
        # API Gateway - Regional (Req 9.7)
        # ------------------------------------------------------------------
        self._api = apigw.RestApi(
            self,
            "AgentCoreApi",
            rest_api_name="agentcore-demo-api",
            endpoint_types=[apigw.EndpointType.REGIONAL],
            deploy_options=apigw.StageOptions(stage_name="prod"),
            default_cors_preflight_options=apigw.CorsOptions(
                allow_origins=apigw.Cors.ALL_ORIGINS,
                allow_methods=apigw.Cors.ALL_METHODS,
                allow_headers=["Content-Type", "Authorization"],
            ),
        )

        # ------------------------------------------------------------------
        # Cognito Authorizer (Req 9.2)
        # ------------------------------------------------------------------
        cognito_authorizer = apigw.CognitoUserPoolsAuthorizer(
            self,
            "CognitoAuthorizer",
            cognito_user_pools=[user_pool],
            authorizer_name="agentcore-demo-cognito-auth",
        )

        # Common auth kwargs for add_method
        auth_kwargs = dict(
            authorizer=cognito_authorizer,
            authorization_type=apigw.AuthorizationType.COGNITO,
        )

        # Lambda integration (proxy)
        gateway_integration = apigw.LambdaIntegration(
            self._lambda_gateway,
            proxy=True,
        )

        # ------------------------------------------------------------------
        # API Routes
        # ------------------------------------------------------------------
        api_resource = self._api.root.add_resource("api")

        # /api/agents (GET)
        agents_resource = api_resource.add_resource("agents")
        agents_resource.add_method("GET", gateway_integration, **auth_kwargs)

        # /api/chat (POST)
        chat_resource = api_resource.add_resource("chat")
        chat_resource.add_method("POST", gateway_integration, **auth_kwargs)

        # /api/memory
        memory_resource = api_resource.add_resource("memory")
        # /api/memory/long-term (GET, DELETE)
        long_term = memory_resource.add_resource("long-term")
        long_term.add_method("GET", gateway_integration, **auth_kwargs)
        long_term_record = long_term.add_resource("{recordId}")
        long_term_record.add_method("DELETE", gateway_integration, **auth_kwargs)
        # /api/memory/{sessionId}/short-term (GET)
        memory_session = memory_resource.add_resource("{sessionId}")
        short_term = memory_session.add_resource("short-term")
        short_term.add_method("GET", gateway_integration, **auth_kwargs)
        # /api/memory/{sessionId}/short-term/{eventId} (DELETE)
        short_term_event = short_term.add_resource("{eventId}")
        short_term_event.add_method("DELETE", gateway_integration, **auth_kwargs)

        # /api/policy
        policy_resource = api_resource.add_resource("policy")
        policy_resource.add_method("POST", gateway_integration, **auth_kwargs)
        policy_resource.add_method("GET", gateway_integration, **auth_kwargs)
        policy_generate = policy_resource.add_resource("generate")
        policy_generate.add_method("POST", gateway_integration, **auth_kwargs)
        policy_item = policy_resource.add_resource("{policyId}")
        policy_item.add_method("DELETE", gateway_integration, **auth_kwargs)

        # /api/eval
        eval_resource = api_resource.add_resource("eval")
        eval_config = eval_resource.add_resource("config")
        eval_config.add_method("POST", gateway_integration, **auth_kwargs)
        eval_run = eval_resource.add_resource("run")
        eval_run.add_method("POST", gateway_integration, **auth_kwargs)
        eval_results = eval_resource.add_resource("results")
        eval_results.add_method("GET", gateway_integration, **auth_kwargs)

        # /api/monitor
        monitor_resource = api_resource.add_resource("monitor")
        monitor_metrics = monitor_resource.add_resource("metrics")
        monitor_metrics.add_method("GET", gateway_integration, **auth_kwargs)
        monitor_traces = monitor_resource.add_resource("traces")
        monitor_traces.add_method("GET", gateway_integration, **auth_kwargs)
        monitor_trace_detail = monitor_traces.add_resource("detail")
        monitor_trace_detail.add_method("GET", gateway_integration, **auth_kwargs)
        monitor_logs = monitor_resource.add_resource("logs")
        monitor_logs.add_method("GET", gateway_integration, **auth_kwargs)

        # /api/guardrail
        guardrail_resource = api_resource.add_resource("guardrail")
        guardrail_resource.add_method("POST", gateway_integration, **auth_kwargs)
        guardrail_resource.add_method("GET", gateway_integration, **auth_kwargs)
        guardrail_binding = guardrail_resource.add_resource("session-binding")
        guardrail_binding.add_method("PUT", gateway_integration, **auth_kwargs)

        # /api/deploy (POST)
        deploy_resource = api_resource.add_resource("deploy")
        deploy_resource.add_method("POST", gateway_integration, **auth_kwargs)

        # ------------------------------------------------------------------
        # WAF - restrict to CloudFront only (Req 9.7)
        # ------------------------------------------------------------------
        # Custom header check: CloudFront adds X-Origin-Verify header
        self._waf_acl = wafv2.CfnWebACL(
            self,
            "ApiWafAcl",
            scope="REGIONAL",
            default_action=wafv2.CfnWebACL.DefaultActionProperty(block={}),
            visibility_config=wafv2.CfnWebACL.VisibilityConfigProperty(
                cloud_watch_metrics_enabled=True,
                metric_name="agentcore-demo-api-waf",
                sampled_requests_enabled=True,
            ),
            rules=[
                wafv2.CfnWebACL.RuleProperty(
                    name="AllowCloudFrontOrigin",
                    priority=0,
                    action=wafv2.CfnWebACL.RuleActionProperty(allow={}),
                    visibility_config=wafv2.CfnWebACL.VisibilityConfigProperty(
                        cloud_watch_metrics_enabled=True,
                        metric_name="allow-cloudfront-origin",
                        sampled_requests_enabled=True,
                    ),
                    statement=wafv2.CfnWebACL.StatementProperty(
                        byte_match_statement=wafv2.CfnWebACL.ByteMatchStatementProperty(
                            field_to_match=wafv2.CfnWebACL.FieldToMatchProperty(
                                single_header={"Name": "x-origin-verify"},
                            ),
                            positional_constraint="EXACTLY",
                            search_string="agentcore-demo-verify-token",
                            text_transformations=[
                                wafv2.CfnWebACL.TextTransformationProperty(
                                    priority=0,
                                    type="NONE",
                                ),
                            ],
                        ),
                    ),
                ),
            ],
        )

        # Associate WAF with API Gateway stage
        wafv2.CfnWebACLAssociation(
            self,
            "ApiWafAssociation",
            resource_arn=self._api.deployment_stage.stage_arn,
            web_acl_arn=self._waf_acl.attr_arn,
        )

        # ------------------------------------------------------------------
        # Tags
        # ------------------------------------------------------------------
        cdk.Tags.of(self).add("Project", "AgentCoreDemoPlatform")
        cdk.Tags.of(self).add("Stack", "Api")

        # ------------------------------------------------------------------
        # Outputs
        # ------------------------------------------------------------------
        cdk.CfnOutput(
            self,
            "ApiGatewayUrl",
            value=self._api.url,
            description="API Gateway endpoint URL",
        )
        cdk.CfnOutput(
            self,
            "LambdaGatewayArn",
            value=self._lambda_gateway.function_arn,
            description="Lambda Gateway function ARN",
        )

    # ------------------------------------------------------------------
    # Exposed properties
    # ------------------------------------------------------------------

    @property
    def api(self) -> apigw.RestApi:
        """The API Gateway REST API."""
        return self._api

    @property
    def lambda_gateway(self) -> _lambda.Function:
        """The Lambda Gateway function."""
        return self._lambda_gateway

    @property
    def waf_acl(self) -> wafv2.CfnWebACL:
        """The WAF Web ACL protecting the API."""
        return self._waf_acl

    @property
    def tool_lambdas(self) -> dict[str, _lambda.Function]:
        """All tool Lambda functions keyed by tool name."""
        return {
            "query_products": self._tool_query_products,
            "get_product_detail": self._tool_get_product_detail,
            "query_orders": self._tool_query_orders,
            "create_order": self._tool_create_order,
            "update_order_status": self._tool_update_order_status,
            "cancel_order": self._tool_cancel_order,
            "create_product": self._tool_create_product,
        }
