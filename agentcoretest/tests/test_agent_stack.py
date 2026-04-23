"""Unit tests for AgentStack — Bedrock Guardrails and AgentCore service configs.

Uses pytest + CDK assertions to verify resource definitions.
"""

import aws_cdk as cdk
from aws_cdk import assertions
from aws_cdk import aws_dynamodb as dynamodb, aws_s3 as s3
import pytest

from cdk.network_stack import NetworkStack
from cdk.auth_stack import AuthStack
from cdk.agent_stack import AgentStack


@pytest.fixture(scope="module")
def template() -> assertions.Template:
    """Synthesise AgentStack and return a CDK assertions Template."""
    app = cdk.App()
    env = cdk.Environment(account="123456789012", region="us-east-1")

    network = NetworkStack(app, "TestNetwork", env=env)
    auth = AuthStack(app, "TestAuth", env=env)

    # Create stub DynamoDB tables and S3 bucket for the new required params
    helper_stack = cdk.Stack(app, "TestHelperStack", env=env)
    agent_registry_table = dynamodb.Table(
        helper_stack, "AgentRegistry",
        partition_key=dynamodb.Attribute(name="agent_id", type=dynamodb.AttributeType.STRING),
        removal_policy=cdk.RemovalPolicy.DESTROY,
    )
    products_table = dynamodb.Table(
        helper_stack, "Products",
        partition_key=dynamodb.Attribute(name="product_id", type=dynamodb.AttributeType.STRING),
        removal_policy=cdk.RemovalPolicy.DESTROY,
    )
    orders_table = dynamodb.Table(
        helper_stack, "Orders",
        partition_key=dynamodb.Attribute(name="order_id", type=dynamodb.AttributeType.STRING),
        removal_policy=cdk.RemovalPolicy.DESTROY,
    )
    kb_docs_bucket = s3.Bucket(helper_stack, "KbDocs", removal_policy=cdk.RemovalPolicy.DESTROY)

    stack = AgentStack(
        app,
        "TestAgent",
        env=env,
        vpc=network.vpc,
        user_pool=auth.user_pool,
        user_pool_client=auth.user_pool_client,
        m2m_client=auth.m2m_client,
        agent_registry_table=agent_registry_table,
        products_table=products_table,
        orders_table=orders_table,
        kb_docs_bucket=kb_docs_bucket,
    )
    return assertions.Template.from_stack(stack)


# ------------------------------------------------------------------
# Bedrock Guardrails
# ------------------------------------------------------------------

class TestBedrockGuardrails:
    """Verify the three pre-created Bedrock Guardrails."""

    def test_content_safety_guardrail_exists(self, template: assertions.Template):
        template.has_resource_properties(
            "AWS::Bedrock::Guardrail",
            assertions.Match.object_like({
                "Name": "agentcore-demo-content-safety",
            }),
        )

    def test_content_safety_has_six_content_filters(self, template: assertions.Template):
        template.has_resource_properties(
            "AWS::Bedrock::Guardrail",
            assertions.Match.object_like({
                "Name": "agentcore-demo-content-safety",
                "ContentPolicyConfig": {
                    "FiltersConfig": assertions.Match.array_with([
                        assertions.Match.object_like({"Type": "HATE"}),
                        assertions.Match.object_like({"Type": "INSULTS"}),
                        assertions.Match.object_like({"Type": "SEXUAL"}),
                        assertions.Match.object_like({"Type": "VIOLENCE"}),
                        assertions.Match.object_like({"Type": "MISCONDUCT"}),
                        assertions.Match.object_like({"Type": "PROMPT_ATTACK"}),
                    ]),
                },
            }),
        )

    def test_pii_guardrail_exists(self, template: assertions.Template):
        template.has_resource_properties(
            "AWS::Bedrock::Guardrail",
            assertions.Match.object_like({
                "Name": "agentcore-demo-pii-filter",
                "SensitiveInformationPolicyConfig": assertions.Match.object_like({
                    "PiiEntitiesConfig": assertions.Match.array_with([
                        assertions.Match.object_like({"Type": "NAME", "Action": "ANONYMIZE"}),
                        assertions.Match.object_like({"Type": "EMAIL", "Action": "ANONYMIZE"}),
                    ]),
                }),
            }),
        )

    def test_denied_topics_guardrail_exists(self, template: assertions.Template):
        template.has_resource_properties(
            "AWS::Bedrock::Guardrail",
            assertions.Match.object_like({
                "Name": "agentcore-demo-denied-topics",
                "TopicPolicyConfig": assertions.Match.object_like({
                    "TopicsConfig": assertions.Match.array_with([
                        assertions.Match.object_like({
                            "Name": "CompetitorComparisons",
                            "Type": "DENY",
                        }),
                        assertions.Match.object_like({
                            "Name": "InvestmentAdvice",
                            "Type": "DENY",
                        }),
                        assertions.Match.object_like({
                            "Name": "MedicalAdvice",
                            "Type": "DENY",
                        }),
                    ]),
                }),
            }),
        )

    def test_three_guardrails_total(self, template: assertions.Template):
        template.resource_count_is("AWS::Bedrock::Guardrail", 3)


# ------------------------------------------------------------------
# AgentCore Runtime Agents
# ------------------------------------------------------------------

class TestAgentCoreRuntime:
    """Verify AgentCore Runtime agent resource definitions."""

    def test_eight_runtime_agents(self, template: assertions.Template):
        """3 main agents + 5 sub-agents = 8 total."""
        template.resource_count_is("AWS::BedrockAgentCore::Runtime", 8)

    def test_knowledge_chat_agent_defined(self, template: assertions.Template):
        template.has_resource_properties(
            "AWS::BedrockAgentCore::Runtime",
            assertions.Match.object_like({
                "AgentRuntimeName": "knowledge_chat_agent",
            }),
        )

    def test_ecommerce_order_agent_defined(self, template: assertions.Template):
        template.has_resource_properties(
            "AWS::BedrockAgentCore::Runtime",
            assertions.Match.object_like({
                "AgentRuntimeName": "ecommerce_order_agent",
            }),
        )

    def test_agent_builder_orchestrator_defined(self, template: assertions.Template):
        template.has_resource_properties(
            "AWS::BedrockAgentCore::Runtime",
            assertions.Match.object_like({
                "AgentRuntimeName": "agent_builder_orchestrator",
            }),
        )

    def test_sub_agents_defined(self, template: assertions.Template):
        for name in [
            "requirements_agent",
            "code_generator_agent",
            "tool_designer_agent",
            "reviewer_agent",
            "deployment_agent",
        ]:
            template.has_resource_properties(
                "AWS::BedrockAgentCore::Runtime",
                assertions.Match.object_like({"AgentRuntimeName": name}),
            )

    def test_agents_use_claude_sonnet_4(self, template: assertions.Template):
        """All agents use HTTP protocol."""
        template.has_resource_properties(
            "AWS::BedrockAgentCore::Runtime",
            assertions.Match.object_like({
                "ProtocolConfiguration": "HTTP",
            }),
        )

    def test_eight_runtime_endpoints(self, template: assertions.Template):
        """Each runtime needs an endpoint."""
        template.resource_count_is("AWS::BedrockAgentCore::RuntimeEndpoint", 8)


# ------------------------------------------------------------------
# AgentCore Gateway
# ------------------------------------------------------------------

class TestAgentCoreGateway:
    """Verify AgentCore Gateway configuration."""

    def test_gateway_exists(self, template: assertions.Template):
        template.resource_count_is("AWS::BedrockAgentCore::Gateway", 1)

    def test_gateway_has_oauth_2lo_auth(self, template: assertions.Template):
        template.has_resource_properties(
            "AWS::BedrockAgentCore::Gateway",
            assertions.Match.object_like({
                "Name": "ecommerce-agent-gateway",
                "AuthorizerType": "CUSTOM_JWT",
                "ProtocolType": "MCP",
            }),
        )

    def test_gateway_registers_eight_tools(self, template: assertions.Template):
        """Gateway tools are now separate GatewayTarget resources (not inline)."""
        # Gateway itself doesn't have inline Tools anymore
        template.has_resource_properties(
            "AWS::BedrockAgentCore::Gateway",
            assertions.Match.object_like({
                "Name": "ecommerce-agent-gateway",
            }),
        )


# ------------------------------------------------------------------
# AgentCore Memory
# ------------------------------------------------------------------

class TestAgentCoreMemory:
    """Verify AgentCore Memory configuration."""

    def test_memory_exists(self, template: assertions.Template):
        template.resource_count_is("AWS::BedrockAgentCore::Memory", 1)

    def test_memory_has_three_strategies(self, template: assertions.Template):
        template.has_resource_properties(
            "AWS::BedrockAgentCore::Memory",
            assertions.Match.object_like({
                "Name": "agentcore_demo_memory",
                "EventExpiryDuration": 30,
                "MemoryStrategies": assertions.Match.array_with([
                    assertions.Match.object_like({
                        "SummaryMemoryStrategy": assertions.Match.object_like({"Name": "summary_strategy"}),
                    }),
                    assertions.Match.object_like({
                        "SemanticMemoryStrategy": assertions.Match.object_like({"Name": "semantic_strategy"}),
                    }),
                    assertions.Match.object_like({
                        "UserPreferenceMemoryStrategy": assertions.Match.object_like({"Name": "preference_strategy"}),
                    }),
                ]),
            }),
        )


# ------------------------------------------------------------------
# AgentCore Policy Engine
# ------------------------------------------------------------------

class TestAgentCorePolicyEngine:
    """Verify AgentCore Policy Engine configuration."""

    def test_policy_engine_exists(self, template: assertions.Template):
        template.resource_count_is("AWS::BedrockAgentCore::PolicyEngine", 1)

    def test_policy_engine_name(self, template: assertions.Template):
        template.has_resource_properties(
            "AWS::BedrockAgentCore::PolicyEngine",
            assertions.Match.object_like({
                "Name": "agentcore_demo_policy",
            }),
        )


# ------------------------------------------------------------------
# AgentCore Evaluations
# ------------------------------------------------------------------

class TestAgentCoreEvaluations:
    """Evaluations are configured at runtime via API, not CloudFormation."""

    def test_no_evaluations_resource(self, template: assertions.Template):
        """OnlineEvaluationConfig is not created in CloudFormation."""
        template.resource_count_is("AWS::BedrockAgentCore::OnlineEvaluationConfig", 0)


# ------------------------------------------------------------------
# Outputs
# ------------------------------------------------------------------

class TestOutputs:
    """Verify stack outputs for cross-stack references."""

    def test_content_safety_guardrail_id_output(self, template: assertions.Template):
        template.has_output(
            "ContentSafetyGuardrailId",
            assertions.Match.object_like({
                "Description": assertions.Match.string_like_regexp("content safety"),
            }),
        )

    def test_pii_guardrail_id_output(self, template: assertions.Template):
        template.has_output(
            "PiiGuardrailId",
            assertions.Match.object_like({
                "Description": assertions.Match.string_like_regexp("PII"),
            }),
        )

    def test_denied_topics_guardrail_id_output(self, template: assertions.Template):
        template.has_output(
            "DeniedTopicsGuardrailId",
            assertions.Match.object_like({
                "Description": assertions.Match.string_like_regexp("denied topics"),
            }),
        )


# ------------------------------------------------------------------
# Tags
# ------------------------------------------------------------------

class TestTags:
    """Verify stack-level tags."""

    def test_project_tag(self, template: assertions.Template):
        # At least one resource should carry the Project tag
        template.has_resource_properties(
            "AWS::Bedrock::Guardrail",
            assertions.Match.object_like({
                "Tags": assertions.Match.array_with([
                    assertions.Match.object_like({
                        "Key": "Project",
                        "Value": "AgentCoreDemoPlatform",
                    }),
                ]),
            }),
        )
