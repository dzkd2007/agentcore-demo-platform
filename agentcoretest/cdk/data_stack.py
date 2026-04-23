"""DataStack - DynamoDB tables, S3 buckets, Bedrock Knowledge Base.

Creates DynamoDB tables (products, orders, agent_registry, session_guardrail),
S3 buckets for knowledge base documents and frontend static assets,
OpenSearch Serverless collection, and Bedrock Knowledge Base with S3 data source.

Requirements:
  3.3:  Knowledge Chat Agent uses Bedrock Knowledge Base for RAG
  3.7:  Pre-load demo documents into S3 KB bucket
  4.4:  DynamoDB products table
  4.5:  DynamoDB orders table with GSI
  6.12: Session-guardrail binding table
  11.1: DynamoDB agent_registry table
  10.2: CDK defines all AWS resources
"""

import os

from constructs import Construct
import aws_cdk as cdk
from aws_cdk import (
    aws_dynamodb as dynamodb,
    aws_iam as iam,
    aws_lambda as _lambda,
    aws_opensearchserverless as aoss,
    aws_s3 as s3,
    custom_resources as cr,
)


class DataStack(cdk.Stack):
    """DynamoDB tables, S3 buckets, and Bedrock KB for AgentCore Demo Platform."""

    def __init__(
        self,
        scope: Construct,
        construct_id: str,
        **kwargs,
    ) -> None:
        super().__init__(scope, construct_id, **kwargs)

        # Prefix derived from stack name for globally unique resource names
        _prefix = self.stack_name.lower().replace("-", "")  # e.g. "agentcoredemodata"

        # ==================================================================
        # 1. DynamoDB Tables - names derived from stack name
        # ==================================================================

        self._products_table = dynamodb.Table(
            self, "ProductsTable",
            table_name=f"{_prefix}-products",
            partition_key=dynamodb.Attribute(name="product_id", type=dynamodb.AttributeType.STRING),
            billing_mode=dynamodb.BillingMode.PAY_PER_REQUEST,
            removal_policy=cdk.RemovalPolicy.DESTROY,
        )

        self._orders_table = dynamodb.Table(
            self, "OrdersTable",
            table_name=f"{_prefix}-orders",
            partition_key=dynamodb.Attribute(name="order_id", type=dynamodb.AttributeType.STRING),
            billing_mode=dynamodb.BillingMode.PAY_PER_REQUEST,
            removal_policy=cdk.RemovalPolicy.DESTROY,
        )
        self._orders_table.add_global_secondary_index(
            index_name="user_name-index",
            partition_key=dynamodb.Attribute(name="user_name", type=dynamodb.AttributeType.STRING),
            sort_key=dynamodb.Attribute(name="created_at", type=dynamodb.AttributeType.STRING),
        )

        self._agent_registry_table = dynamodb.Table(
            self, "AgentRegistryTable",
            table_name=f"{_prefix}-agent-registry",
            partition_key=dynamodb.Attribute(name="agent_id", type=dynamodb.AttributeType.STRING),
            billing_mode=dynamodb.BillingMode.PAY_PER_REQUEST,
            removal_policy=cdk.RemovalPolicy.DESTROY,
        )

        self._session_guardrail_table = dynamodb.Table(
            self, "SessionGuardrailTable",
            table_name=f"{_prefix}-session-guardrail",
            partition_key=dynamodb.Attribute(name="session_id", type=dynamodb.AttributeType.STRING),
            billing_mode=dynamodb.BillingMode.PAY_PER_REQUEST,
            removal_policy=cdk.RemovalPolicy.DESTROY,
        )

        # ==================================================================
        # 2. S3 Buckets
        # ==================================================================

        self._kb_docs_bucket = s3.Bucket(
            self, "KbDocsBucket",
            bucket_name=f"{_prefix}-kb-docs",
            block_public_access=s3.BlockPublicAccess.BLOCK_ALL,
            removal_policy=cdk.RemovalPolicy.DESTROY,
            auto_delete_objects=True,
        )

        self._frontend_bucket = s3.Bucket(
            self, "FrontendBucket",
            bucket_name=f"{_prefix}-frontend",
            removal_policy=cdk.RemovalPolicy.DESTROY,
            auto_delete_objects=True,
            website_index_document="index.html",
            website_error_document="index.html",
            block_public_access=s3.BlockPublicAccess.BLOCK_ALL,
        )

        # S3 Bucket Policies
        self._kb_docs_bucket.add_to_resource_policy(
            iam.PolicyStatement(
                sid="DenyNonAccountAccess",
                effect=iam.Effect.DENY,
                principals=[iam.AnyPrincipal()],
                actions=["s3:*"],
                resources=[self._kb_docs_bucket.bucket_arn, f"{self._kb_docs_bucket.bucket_arn}/*"],
                conditions={"StringNotEquals": {"aws:PrincipalAccount": self.account}},
            )
        )
        self._frontend_bucket.add_to_resource_policy(
            iam.PolicyStatement(
                sid="DenyNonAccountAccess",
                effect=iam.Effect.DENY,
                principals=[iam.AnyPrincipal()],
                actions=["s3:GetObject"],
                resources=[f"{self._frontend_bucket.bucket_arn}/*"],
                conditions={"StringNotEquals": {"aws:PrincipalAccount": self.account}},
            )
        )

        # ==================================================================
        # 3. OpenSearch Serverless Collection (vector store for Bedrock KB)
        # ==================================================================

        # Encryption policy (required before collection creation)
        _aoss_enc_policy = aoss.CfnSecurityPolicy(
            self, "AossEncryptionPolicy",
            name=f"{_prefix}-enc",
            type="encryption",
            policy=cdk.Fn.sub(
                '{"Rules":[{"ResourceType":"collection","Resource":["collection/${name}"]}],"AWSOwnedKey":true}',
                {"name": f"{_prefix}-kb"},
            ),
        )

        # Network policy - allow access from the account
        _aoss_net_policy = aoss.CfnSecurityPolicy(
            self, "AossNetworkPolicy",
            name=f"{_prefix}-net",
            type="network",
            policy=cdk.Fn.sub(
                '[{"Rules":[{"ResourceType":"collection","Resource":["collection/${name}"]},{"ResourceType":"dashboard","Resource":["collection/${name}"]}],"AllowFromPublic":true}]',
                {"name": f"{_prefix}-kb"},
            ),
        )

        self._aoss_collection = aoss.CfnCollection(
            self, "AossCollection",
            name=f"{_prefix}-kb",
            type="VECTORSEARCH",
            description="Vector store for Bedrock Knowledge Base",
        )
        # Collection requires encryption + network policies to exist first
        self._aoss_collection.add_dependency(_aoss_enc_policy)
        self._aoss_collection.add_dependency(_aoss_net_policy)

        # Data access policy - grant the KB role and account root access
        # Account root is needed for CfnIndex (CloudFormation creates the index)
        self._kb_role = iam.Role(
            self, "BedrockKbRole",
            role_name=f"{_prefix}-bedrock-kb-role",
            assumed_by=iam.ServicePrincipal("bedrock.amazonaws.com"),
            description="IAM role for Bedrock Knowledge Base - S3 + OpenSearch Serverless access",
        )
        self._kb_docs_bucket.grant_read(self._kb_role)
        self._kb_role.add_to_policy(
            iam.PolicyStatement(
                sid="AossAccess",
                actions=["aoss:APIAccessAll"],
                resources=[self._aoss_collection.attr_arn],
            )
        )
        self._kb_role.add_to_policy(
            iam.PolicyStatement(
                sid="BedrockEmbedding",
                actions=["bedrock:InvokeModel"],
                resources=[
                    f"arn:aws:bedrock:{cdk.Aws.REGION}::foundation-model/amazon.titan-embed-text-v2:0",
                ],
            )
        )

        _aoss_data_policy = aoss.CfnAccessPolicy(
            self, "AossDataAccessPolicy",
            name=f"{_prefix}-data",
            type="data",
            policy=cdk.Fn.sub(
                '[{"Rules":[{"ResourceType":"index","Resource":["index/${col}/*"],"Permission":["aoss:*"]},{"ResourceType":"collection","Resource":["collection/${col}"],"Permission":["aoss:*"]}],"Principal":["${role}","arn:aws:iam::${AWS::AccountId}:root"]}]',
                {
                    "col": f"{_prefix}-kb",
                    "role": self._kb_role.role_arn,
                },
            ),
        )

        # ==================================================================
        # 5. Seed Data (Custom Resource)
        # ==================================================================

        seed_data_handler = _lambda.Function(
            self, "SeedDataHandler",
            runtime=_lambda.Runtime.PYTHON_3_12,
            handler="handler.handler",
            code=_lambda.Code.from_asset(
                os.path.join(os.path.dirname(__file__), "custom_resources", "seed_data"),
            ),
            timeout=cdk.Duration.minutes(2),
            environment={
                "PRODUCTS_TABLE_NAME": self._products_table.table_name,
                "AGENT_REGISTRY_TABLE_NAME": self._agent_registry_table.table_name,
                "KB_DOCS_BUCKET_NAME": self._kb_docs_bucket.bucket_name,
            },
        )
        self._products_table.grant_write_data(seed_data_handler)
        self._agent_registry_table.grant_write_data(seed_data_handler)
        self._kb_docs_bucket.grant_write(seed_data_handler)

        seed_data_provider = cr.Provider(
            self, "SeedDataProvider",
            on_event_handler=seed_data_handler,
        )
        cdk.CustomResource(
            self, "SeedDataResource",
            service_token=seed_data_provider.service_token,
        )

        # ==================================================================
        # Tags & Outputs
        # ==================================================================
        cdk.Tags.of(self).add("Project", "AgentCoreDemoPlatform")
        cdk.Tags.of(self).add("Stack", "Data")

        for name, value, desc in [
            ("ProductsTableName", self._products_table.table_name, "DynamoDB products table"),
            ("OrdersTableName", self._orders_table.table_name, "DynamoDB orders table"),
            ("AgentRegistryTableName", self._agent_registry_table.table_name, "DynamoDB agent_registry table"),
            ("SessionGuardrailTableName", self._session_guardrail_table.table_name, "DynamoDB session-guardrail table"),
            ("KbDocsBucketName", self._kb_docs_bucket.bucket_name, "S3 KB docs bucket"),
            ("FrontendBucketName", self._frontend_bucket.bucket_name, "S3 frontend bucket"),
            ("AossCollectionArn", self._aoss_collection.attr_arn, "OpenSearch Serverless collection ARN"),
            ("AossCollectionEndpoint", self._aoss_collection.attr_collection_endpoint, "OpenSearch Serverless collection endpoint"),
        ]:
            cdk.CfnOutput(self, name, value=value, description=desc)

    # ==================================================================
    # Exposed properties
    # ==================================================================

    @property
    def products_table(self) -> dynamodb.ITable:
        return self._products_table

    @property
    def orders_table(self) -> dynamodb.ITable:
        return self._orders_table

    @property
    def agent_registry_table(self) -> dynamodb.ITable:
        return self._agent_registry_table

    @property
    def session_guardrail_table(self) -> dynamodb.ITable:
        return self._session_guardrail_table

    @property
    def kb_docs_bucket(self) -> s3.IBucket:
        return self._kb_docs_bucket

    @property
    def frontend_bucket(self) -> s3.IBucket:
        return self._frontend_bucket

    @property
    def kb_role(self) -> iam.IRole:
        """IAM role for Bedrock Knowledge Base."""
        return self._kb_role

    @property
    def aoss_collection_arn(self) -> str:
        """OpenSearch Serverless collection ARN."""
        return self._aoss_collection.attr_arn

    @property
    def aoss_collection_endpoint(self) -> str:
        """OpenSearch Serverless collection endpoint."""
        return self._aoss_collection.attr_collection_endpoint
