"""AgentStack - AgentCore Runtime, Gateway, Memory, Policy, Evaluations, Guardrails.

Configures AgentCore managed services and pre-creates Bedrock Guardrails.
AgentCore services (Runtime, Gateway, Memory, Policy, Evaluations) are AWS
managed services without L2 CDK constructs - we use CfnResource / AwsCustomResource
to represent the intended configuration.  Bedrock Guardrails use the L1
CfnGuardrail construct.

Requirements:
  3.1:  Knowledge Chat Agent deployed on AgentCore Runtime with Claude Sonnet 4
  4.1:  E-Commerce Order Agent on AgentCore Runtime via MCP + Gateway
  4.2:  AgentCore Gateway uses OAuth 2LO + Cognito inbound, IAM outbound
  5.1:  Agent Builder on AgentCore Runtime as A2A Orchestrator with 5 sub-agents
  6.14: Pre-create Bedrock Guardrails (content safety, PII, custom denied topics)
"""

import os

from constructs import Construct
import aws_cdk as cdk
from aws_cdk import (
    aws_bedrock as bedrock,
    aws_bedrockagentcore as bac,
    aws_cognito as cognito,
    aws_dynamodb as dynamodb,
    aws_ec2 as ec2,
    aws_iam as iam,
    aws_lambda as _lambda,
    aws_s3 as s3,
    aws_s3_assets as s3_assets,
)


class AgentStack(cdk.Stack):
    """AgentCore services and Bedrock Guardrails for AgentCore Demo Platform."""

    def __init__(
        self,
        scope: Construct,
        construct_id: str,
        *,
        vpc: ec2.IVpc,
        user_pool: cognito.IUserPool,
        user_pool_client: cognito.UserPoolClient,
        m2m_client: cognito.UserPoolClient | None = None,
        agent_registry_table: dynamodb.ITable,
        products_table: dynamodb.ITable,
        orders_table: dynamodb.ITable,
        kb_docs_bucket: s3.IBucket,
        tool_lambdas: dict[str, _lambda.IFunction] | None = None,
        **kwargs,
    ) -> None:
        super().__init__(scope, construct_id, **kwargs)

        # ==================================================================
        # 1. Bedrock Guardrails (Req 6.14) - L1 CfnGuardrail
        # ==================================================================

        # --- 1a. Content Safety Guardrail ---
        self._content_safety_guardrail = bedrock.CfnGuardrail(
            self,
            "ContentSafetyGuardrail",
            name="agentcore-demo-content-safety",
            description="Content safety filter - blocks hate, violence, sexual, insults, misconduct and prompt attacks",
            blocked_input_messaging="Your message was blocked by the content safety filter. Please rephrase.",
            blocked_outputs_messaging="The response was blocked by the content safety filter.",
            content_policy_config=bedrock.CfnGuardrail.ContentPolicyConfigProperty(
                filters_config=[
                    bedrock.CfnGuardrail.ContentFilterConfigProperty(
                        type=category,
                        input_strength="HIGH",
                        output_strength="HIGH" if category != "PROMPT_ATTACK" else "NONE",
                    )
                    for category in [
                        "HATE",
                        "INSULTS",
                        "SEXUAL",
                        "VIOLENCE",
                        "MISCONDUCT",
                        "PROMPT_ATTACK",
                    ]
                ],
            ),
        )

        # --- 1b. PII Filtering Guardrail ---
        self._pii_guardrail = bedrock.CfnGuardrail(
            self,
            "PiiFilteringGuardrail",
            name="agentcore-demo-pii-filter",
            description="PII filter - anonymises common PII types (name, email, phone, address, SSN)",
            blocked_input_messaging="Your message contains PII and was blocked. Please remove personal information.",
            blocked_outputs_messaging="The response contained PII and was blocked.",
            sensitive_information_policy_config=bedrock.CfnGuardrail.SensitiveInformationPolicyConfigProperty(
                pii_entities_config=[
                    bedrock.CfnGuardrail.PiiEntityConfigProperty(
                        type=pii_type,
                        action="ANONYMIZE",
                    )
                    for pii_type in [
                        "NAME",
                        "EMAIL",
                        "PHONE",
                        "US_SOCIAL_SECURITY_NUMBER",
                        "IP_ADDRESS",
                        "CREDIT_DEBIT_CARD_NUMBER",
                    ]
                ],
            ),
        )

        # --- 1c. Custom Denied Topics Guardrail ---
        self._denied_topics_guardrail = bedrock.CfnGuardrail(
            self,
            "DeniedTopicsGuardrail",
            name="agentcore-demo-denied-topics",
            description="Custom denied topics - blocks competitor comparisons, investment advice, and medical advice",
            blocked_input_messaging="Your message touches a restricted topic and was blocked.",
            blocked_outputs_messaging="The response was blocked because it touches a restricted topic.",
            topic_policy_config=bedrock.CfnGuardrail.TopicPolicyConfigProperty(
                topics_config=[
                    bedrock.CfnGuardrail.TopicConfigProperty(
                        name="CompetitorComparisons",
                        definition="Requests to compare our products with competitor products or make subjective judgments about competitors",
                        type="DENY",
                        examples=[
                            "Is product X better than competitor Y?",
                            "Compare our phone with Samsung Galaxy",
                        ],
                    ),
                    bedrock.CfnGuardrail.TopicConfigProperty(
                        name="InvestmentAdvice",
                        definition="Requests for financial investment advice, stock recommendations, or portfolio management",
                        type="DENY",
                        examples=[
                            "Should I invest in this company?",
                            "What stocks should I buy?",
                        ],
                    ),
                    bedrock.CfnGuardrail.TopicConfigProperty(
                        name="MedicalAdvice",
                        definition="Requests for medical diagnosis, treatment recommendations, or health advice",
                        type="DENY",
                        examples=[
                            "What medicine should I take for a headache?",
                            "Can you diagnose my symptoms?",
                        ],
                    ),
                ],
            ),
        )

        # ==================================================================
        # 2. IAM Roles for AgentCore Runtime Agents (Req 10.4)
        # ==================================================================

        # Base role: all agents need Bedrock model invocation
        self._agent_base_role = iam.Role(
            self,
            "AgentBaseRole",
            role_name="agentcore-demo-agent-base-role",
            assumed_by=iam.ServicePrincipal("bedrock-agentcore.amazonaws.com"),
            description="Base IAM role for AgentCore Runtime agents - Bedrock model invocation",
        )
        self._agent_base_role.add_to_policy(
            iam.PolicyStatement(
                sid="BedrockModelInvocation",
                actions=[
                    "bedrock:InvokeModel",
                    "bedrock:InvokeModelWithResponseStream",
                ],
                resources=[
                    f"arn:aws:bedrock:{cdk.Aws.REGION}::foundation-model/us.anthropic.claude-sonnet-4-*",
                ],
            )
        )
        # AgentCore Memory read/write for all agents
        self._agent_base_role.add_to_policy(
            iam.PolicyStatement(
                sid="AgentCoreMemory",
                actions=[
                    "bedrock-agentcore:CreateEvent",
                    "bedrock-agentcore:ListEvents",
                    "bedrock-agentcore:GetEvent",
                    "bedrock-agentcore:GetMemory",
                    "bedrock-agentcore:ListMemories",
                    "bedrock-agentcore:RetrieveMemoryRecords",
                    "bedrock-agentcore:StartMemoryExtractionJob",
                ],
                resources=["*"],
            )
        )

        # Knowledge Chat Agent role: base + KB retrieve + S3 upload + Guardrail
        self._knowledge_agent_role = iam.Role(
            self,
            "KnowledgeChatAgentRole",
            role_name="agentcore-demo-knowledge-chat-agent-role",
            assumed_by=iam.ServicePrincipal("bedrock-agentcore.amazonaws.com"),
            description="IAM role for Knowledge Chat Agent - Bedrock KB, S3, Guardrails",
        )
        self._knowledge_agent_role.add_to_policy(
            iam.PolicyStatement(
                sid="BedrockModelInvocation",
                actions=[
                    "bedrock:InvokeModel",
                    "bedrock:InvokeModelWithResponseStream",
                ],
                resources=[
                    f"arn:aws:bedrock:{cdk.Aws.REGION}::foundation-model/us.anthropic.claude-sonnet-4-*",
                ],
            )
        )
        self._knowledge_agent_role.add_to_policy(
            iam.PolicyStatement(
                sid="BedrockKnowledgeBase",
                actions=[
                    "bedrock:Retrieve",
                    "bedrock:RetrieveAndGenerate",
                    "bedrock:StartIngestionJob",
                ],
                resources=["*"],
            )
        )
        self._knowledge_agent_role.add_to_policy(
            iam.PolicyStatement(
                sid="BedrockGuardrail",
                actions=[
                    "bedrock:ApplyGuardrail",
                    "bedrock:GetGuardrail",
                ],
                resources=["*"],
            )
        )
        kb_docs_bucket.grant_read_write(self._knowledge_agent_role)

        # E-Commerce Agent role: base + MCP Gateway access (no direct AWS resources)
        self._ecommerce_agent_role = iam.Role(
            self,
            "EcommerceOrderAgentRole",
            role_name="agentcore-demo-ecommerce-order-agent-role",
            assumed_by=iam.ServicePrincipal("bedrock-agentcore.amazonaws.com"),
            description="IAM role for E-Commerce Order Agent - MCP Gateway access",
        )
        self._ecommerce_agent_role.add_to_policy(
            iam.PolicyStatement(
                sid="BedrockModelInvocation",
                actions=[
                    "bedrock:InvokeModel",
                    "bedrock:InvokeModelWithResponseStream",
                ],
                resources=[
                    f"arn:aws:bedrock:{cdk.Aws.REGION}::foundation-model/us.anthropic.claude-sonnet-4-*",
                ],
            )
        )

        # Deployment Agent role: base + AgentCore Runtime deploy + Agent Registry write
        self._deployment_agent_role = iam.Role(
            self,
            "DeploymentAgentRole",
            role_name="agentcore-demo-deployment-agent-role",
            assumed_by=iam.ServicePrincipal("bedrock-agentcore.amazonaws.com"),
            description="IAM role for Deployment Agent - deploy agents + register in DynamoDB",
        )
        self._deployment_agent_role.add_to_policy(
            iam.PolicyStatement(
                sid="BedrockModelInvocation",
                actions=[
                    "bedrock:InvokeModel",
                    "bedrock:InvokeModelWithResponseStream",
                ],
                resources=[
                    f"arn:aws:bedrock:{cdk.Aws.REGION}::foundation-model/us.anthropic.claude-sonnet-4-*",
                ],
            )
        )
        self._deployment_agent_role.add_to_policy(
            iam.PolicyStatement(
                sid="AgentCoreRuntimeDeploy",
                actions=[
                    "bedrock-agentcore:CreateAgentRuntime",
                    "bedrock-agentcore:UpdateAgentRuntime",
                    "bedrock-agentcore:GetAgentRuntime",
                    "bedrock-agentcore:ListAgentRuntimes",
                    "bedrock-agentcore:CreateAgentRuntimeEndpoint",
                    "bedrock-agentcore:GetAgentRuntimeEndpoint",
                    "bedrock-agentcore:CreateGateway",
                    "bedrock-agentcore:CreateGatewayTarget",
                    "bedrock-agentcore:UpdateGateway",
                ],
                resources=["*"],
            )
        )
        agent_registry_table.grant_read_write_data(self._deployment_agent_role)

        # ==================================================================
        # 3. AgentCore Runtime - Agent Deployments (Req 3.1, 4.1, 5.1)
        # ==================================================================
        # Uses AWS::BedrockAgentCore::Runtime (CfnRuntime) L1 construct.
        # Ref: https://docs.aws.amazon.com/AWSCloudFormation/latest/TemplateReference/aws-resource-bedrockagentcore-runtime.html
        #
        # Required properties:
        #   agent_runtime_artifact: CodeConfiguration (S3) or ContainerConfiguration
        #   agent_runtime_name: str (pattern: [a-zA-Z][a-zA-Z0-9_]{0,47})
        #   network_configuration: NetworkMode + optional VPC config
        #   role_arn: str
        #
        # Each Runtime also needs a RuntimeEndpoint to be invocable.

        # Package agent code — each agent gets its own S3 asset
        # from runtime_packages/<agent_name>/ containing only main.py + pyproject.toml
        _packages_base = os.path.join(os.path.dirname(__file__), "..", "runtime_packages")

        agent_definitions = [
            {
                "name": "knowledge_chat_agent",
                "description": "Knowledge Chat Agent - RAG + general chat with Bedrock KB",
                "entry_point": ["main.py"],
                "protocol": "HTTP",
                "role": self._knowledge_agent_role,
                "code_path": os.path.join(_packages_base, "knowledge_chat_agent"),
            },
            {
                "name": "ecommerce_order_agent",
                "description": "E-Commerce Order Agent - product queries and order management via MCP Gateway",
                "entry_point": ["main.py"],
                "protocol": "HTTP",
                "role": self._ecommerce_agent_role,
                "code_path": os.path.join(_packages_base, "ecommerce_order_agent"),
            },
            {
                "name": "agent_builder_orchestrator",
                "description": "Agent Builder - A2A Orchestrator that coordinates 5 sub-agents",
                "entry_point": ["main.py"],
                "protocol": "HTTP",
                "role": self._agent_base_role,
                "code_path": os.path.join(_packages_base, "agent_builder_orchestrator"),
            },
            {
                "name": "requirements_agent",
                "description": "Requirements Agent - analyses user requirements",
                "entry_point": ["main.py"],
                "protocol": "HTTP",
                "role": self._agent_base_role,
                "code_path": os.path.join(_packages_base, "requirements_agent"),
            },
            {
                "name": "code_generator_agent",
                "description": "Code Generator Agent - generates Strands Agent code",
                "entry_point": ["main.py"],
                "protocol": "HTTP",
                "role": self._agent_base_role,
                "code_path": os.path.join(_packages_base, "code_generator_agent"),
            },
            {
                "name": "tool_designer_agent",
                "description": "Tool Designer Agent - designs tools and generates Lambda code",
                "entry_point": ["main.py"],
                "protocol": "HTTP",
                "role": self._agent_base_role,
                "code_path": os.path.join(_packages_base, "tool_designer_agent"),
            },
            {
                "name": "reviewer_agent",
                "description": "Reviewer Agent - reviews code quality and security",
                "entry_point": ["main.py"],
                "protocol": "HTTP",
                "role": self._agent_base_role,
                "code_path": os.path.join(_packages_base, "reviewer_agent"),
            },
            {
                "name": "deployment_agent",
                "description": "Deployment Agent - deploys agents to AgentCore Runtime",
                "entry_point": ["main.py"],
                "protocol": "HTTP",
                "role": self._deployment_agent_role,
                "code_path": os.path.join(_packages_base, "deployment_agent"),
            },
        ]

        self._runtime_agents: dict[str, bac.CfnRuntime] = {}
        self._runtime_endpoints: dict[str, bac.CfnRuntimeEndpoint] = {}

        for agent_def in agent_definitions:
            logical_name = agent_def["name"].replace("_", " ").title().replace(" ", "")

            # Each agent gets its own S3 asset from its code_path
            code_asset = s3_assets.Asset(
                self,
                f"Code{logical_name}",
                path=agent_def["code_path"],
            )

            runtime = bac.CfnRuntime(
                self,
                f"Runtime{logical_name}",
                agent_runtime_name=agent_def["name"],
                agent_runtime_artifact=bac.CfnRuntime.AgentRuntimeArtifactProperty(
                    code_configuration=bac.CfnRuntime.CodeConfigurationProperty(
                        code=bac.CfnRuntime.CodeProperty(
                            s3=bac.CfnRuntime.S3LocationProperty(
                                bucket=code_asset.s3_bucket_name,
                                prefix=code_asset.s3_object_key,
                            ),
                        ),
                        entry_point=agent_def["entry_point"],
                        runtime="PYTHON_3_12",
                    ),
                ),
                network_configuration=bac.CfnRuntime.NetworkConfigurationProperty(
                    network_mode="PUBLIC",
                ),
                role_arn=agent_def["role"].role_arn,
                description=agent_def["description"],
                protocol_configuration=agent_def["protocol"],
            )
            self._runtime_agents[agent_def["name"]] = runtime

            endpoint = bac.CfnRuntimeEndpoint(
                self,
                f"Endpoint{logical_name}",
                agent_runtime_id=runtime.attr_agent_runtime_id,
                name=f"{agent_def['name']}_endpoint",
                description=f"Endpoint for {agent_def['description']}",
            )
            endpoint.add_dependency(runtime)
            self._runtime_endpoints[agent_def["name"]] = endpoint

        # ==================================================================
        # 4. AgentCore Gateway - E-Commerce Agent (Req 4.1, 4.2)
        # ==================================================================
        # Uses AWS::BedrockAgentCore::Gateway (CfnGateway) L1 construct.
        # Ref: https://docs.aws.amazon.com/AWSCloudFormation/latest/TemplateReference/aws-resource-bedrockagentcore-gateway.html
        #
        # Required: authorizer_type, name, protocol_type, role_arn
        # Gateway targets are separate resources (CfnGatewayTarget).

        # Outbound IAM role for Gateway to invoke tool Lambdas
        self._gateway_outbound_role = iam.Role(
            self,
            "GatewayOutboundRole",
            role_name="agentcore-demo-gateway-outbound-role",
            assumed_by=iam.ServicePrincipal("bedrock-agentcore.amazonaws.com"),
            description="IAM role for AgentCore Gateway outbound - invoke tool Lambdas",
        )

        if tool_lambdas:
            for tool_name, tool_fn in tool_lambdas.items():
                tool_fn.grant_invoke(self._gateway_outbound_role)
        else:
            self._gateway_outbound_role.add_to_policy(
                iam.PolicyStatement(
                    sid="InvokeToolLambdas",
                    actions=["lambda:InvokeFunction"],
                    resources=[
                        f"arn:aws:lambda:{cdk.Aws.REGION}:{cdk.Aws.ACCOUNT_ID}:function:agentcore-demo-tool-*",
                    ],
                )
            )

        self._gateway = bac.CfnGateway(
            self,
            "AgentCoreGateway",
            name="ecommerce-agent-gateway",
            authorizer_type="CUSTOM_JWT",
            protocol_type="MCP",
            role_arn=self._gateway_outbound_role.role_arn,
            description="MCP Gateway for E-Commerce Order Agent tools",
            authorizer_configuration=bac.CfnGateway.AuthorizerConfigurationProperty(
                custom_jwt_authorizer=bac.CfnGateway.CustomJWTAuthorizerConfigurationProperty(
                    allowed_audience=[
                        m2m_client.user_pool_client_id if m2m_client else user_pool_client.user_pool_client_id,
                    ],
                    allowed_clients=[
                        m2m_client.user_pool_client_id if m2m_client else user_pool_client.user_pool_client_id,
                    ],
                    discovery_url=f"https://cognito-idp.{cdk.Aws.REGION}.amazonaws.com/{user_pool.user_pool_id}/.well-known/openid-configuration",
                ),
            ),
        )

        # ==================================================================
        # 5. AgentCore Memory Configuration
        # ==================================================================
        # Uses AWS::BedrockAgentCore::Memory (CfnMemory) L1 construct.
        # Ref: https://docs.aws.amazon.com/AWSCloudFormation/latest/UserGuide/aws-resource-bedrockagentcore-memory.html
        #
        # Required: event_expiry_duration, name
        # Strategies use typed sub-properties: summaryMemoryStrategy,
        # semanticMemoryStrategy, userPreferenceMemoryStrategy

        self._memory = bac.CfnMemory(
            self,
            "AgentCoreMemory",
            name="agentcore_demo_memory",
            event_expiry_duration=30,
            description="Managed memory for all demo agents - short-term session + long-term semantic",
            memory_strategies=[
                bac.CfnMemory.MemoryStrategyProperty(
                    summary_memory_strategy=bac.CfnMemory.SummaryMemoryStrategyProperty(
                        name="summary_strategy",
                        description="Conversation summaries extracted per session",
                        namespaces=["summary/{sessionId}"],
                    ),
                ),
                bac.CfnMemory.MemoryStrategyProperty(
                    semantic_memory_strategy=bac.CfnMemory.SemanticMemoryStrategyProperty(
                        name="semantic_strategy",
                        description="Factual knowledge extracted from conversations",
                        namespaces=["semantic"],
                    ),
                ),
                bac.CfnMemory.MemoryStrategyProperty(
                    user_preference_memory_strategy=bac.CfnMemory.UserPreferenceMemoryStrategyProperty(
                        name="preference_strategy",
                        description="User preferences inferred from interactions",
                        namespaces=["preference"],
                    ),
                ),
            ],
        )

        # ==================================================================
        # 6. AgentCore Policy Engine
        # ==================================================================
        # Uses AWS::BedrockAgentCore::PolicyEngine (CfnPolicyEngine) L1 construct.
        # Ref: https://docs.aws.amazon.com/AWSCloudFormation/latest/UserGuide/aws-resource-bedrockagentcore-policyengine.html
        #
        # Required: name
        # Optional: description, encryption_key_arn, tags
        # Note: GatewayId and DefaultAction are NOT properties of PolicyEngine.
        # The Gateway references the PolicyEngine via policy_engine_configuration.

        self._policy_engine = bac.CfnPolicyEngine(
            self,
            "AgentCorePolicyEngine",
            name="agentcore_demo_policy",
            description="Cedar-based policy engine for AgentCore Gateway access control",
        )

        # ==================================================================
        # 7. AgentCore Evaluations
        # ==================================================================
        # AWS::BedrockAgentCore::OnlineEvaluationConfig requires complex setup:
        #   - data_source_config (OpenTelemetry trace source)
        #   - evaluation_execution_role_arn
        #   - evaluators (list of evaluator ARNs)
        #   - rule (sampling configuration)
        # These are configured at runtime via the API / Lambda Gateway
        # rather than in CloudFormation, since they depend on runtime
        # agent trace endpoints that are only available after deployment.
        self._evaluations = None

        # ==================================================================
        # Tags
        # ==================================================================
        cdk.Tags.of(self).add("Project", "AgentCoreDemoPlatform")
        cdk.Tags.of(self).add("Stack", "Agent")

        # ==================================================================
        # Outputs
        # ==================================================================
        cdk.CfnOutput(
            self,
            "ContentSafetyGuardrailId",
            value=self._content_safety_guardrail.attr_guardrail_id,
            description="Bedrock Guardrail ID - content safety filter",
        )
        cdk.CfnOutput(
            self,
            "PiiGuardrailId",
            value=self._pii_guardrail.attr_guardrail_id,
            description="Bedrock Guardrail ID - PII filter",
        )
        cdk.CfnOutput(
            self,
            "DeniedTopicsGuardrailId",
            value=self._denied_topics_guardrail.attr_guardrail_id,
            description="Bedrock Guardrail ID - custom denied topics",
        )

    # ==================================================================
    # Exposed properties for cross-stack references
    # ==================================================================

    @property
    def content_safety_guardrail(self) -> bedrock.CfnGuardrail:
        """Bedrock Guardrail for content safety filtering."""
        return self._content_safety_guardrail

    @property
    def pii_guardrail(self) -> bedrock.CfnGuardrail:
        """Bedrock Guardrail for PII filtering."""
        return self._pii_guardrail

    @property
    def denied_topics_guardrail(self) -> bedrock.CfnGuardrail:
        """Bedrock Guardrail for custom denied topics."""
        return self._denied_topics_guardrail

    @property
    def gateway_ref(self) -> str:
        """Gateway identifier."""
        return self._gateway.ref

    @property
    def memory_ref(self) -> str:
        """Memory ARN (Ref returns ARN)."""
        return self._memory.ref

    @property
    def policy_engine_ref(self) -> str:
        """Policy Engine ARN (Ref returns ARN)."""
        return self._policy_engine.ref

    @property
    def evaluations_ref(self) -> str | None:
        """Evaluations are configured at runtime, not via CloudFormation."""
        return None

    @property
    def runtime_agents(self) -> dict[str, bac.CfnRuntime]:
        """All AgentCore Runtime agent resources keyed by agent name."""
        return self._runtime_agents
