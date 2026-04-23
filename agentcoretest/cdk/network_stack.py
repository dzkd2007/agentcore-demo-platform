"""NetworkStack — VPC and network resources.

Creates VPC with 2 AZs, private + public subnets, single NAT Gateway,
VPC Interface Endpoints (PrivateLink) and Gateway Endpoints.

Requirements:
  9.7:  CloudFront as only public entry, API Gateway Regional + WAF
  9.8:  All Lambda functions in VPC private subnets
  9.9:  VPC Interface Endpoints for AgentCore Runtime, Gateway, Bedrock,
        CloudWatch, OpenSearch Serverless
  9.10: VPC Gateway Endpoints for DynamoDB, S3
  9.11: NAT Gateway only for AgentCore control plane API low-frequency ops
  10.2: CDK defines all AWS resources
"""

from constructs import Construct
import aws_cdk as cdk
from aws_cdk import (
    aws_ec2 as ec2,
    aws_iam as iam,
)


class NetworkStack(cdk.Stack):
    """VPC and networking infrastructure for AgentCore Demo Platform."""

    def __init__(
        self,
        scope: Construct,
        construct_id: str,
        **kwargs,
    ) -> None:
        super().__init__(scope, construct_id, **kwargs)

        # --- VPC: 2 AZs, public + private subnets, single NAT Gateway ---
        self._vpc = ec2.Vpc(
            self,
            "AgentCoreVpc",
            max_azs=2,
            nat_gateways=1,  # Req 9.11: single NAT for cost optimisation
            subnet_configuration=[
                ec2.SubnetConfiguration(
                    name="Public",
                    subnet_type=ec2.SubnetType.PUBLIC,
                    cidr_mask=24,
                ),
                ec2.SubnetConfiguration(
                    name="Private",
                    subnet_type=ec2.SubnetType.PRIVATE_WITH_EGRESS,
                    cidr_mask=24,
                ),
            ],
        )


        # --- Security group for VPC Endpoints ---
        self._endpoints_sg = ec2.SecurityGroup(
            self,
            "VpcEndpointsSg",
            vpc=self._vpc,
            description="Security group for VPC Interface Endpoints",
            allow_all_outbound=True,
        )
        self._endpoints_sg.add_ingress_rule(
            peer=ec2.Peer.ipv4(self._vpc.vpc_cidr_block),
            connection=ec2.Port.tcp(443),
            description="Allow HTTPS from VPC CIDR",
        )

        # --- VPC Interface Endpoints (PrivateLink) — Req 9.9 ---

        # Bedrock Runtime
        self._bedrock_endpoint = ec2.InterfaceVpcEndpoint(
            self,
            "BedrockRuntimeEndpoint",
            vpc=self._vpc,
            service=ec2.InterfaceVpcEndpointAwsService.BEDROCK_RUNTIME,
            subnets=ec2.SubnetSelection(
                subnet_type=ec2.SubnetType.PRIVATE_WITH_EGRESS,
            ),
            security_groups=[self._endpoints_sg],
            private_dns_enabled=True,
        )

        # CloudWatch Logs
        self._cloudwatch_logs_endpoint = ec2.InterfaceVpcEndpoint(
            self,
            "CloudWatchLogsEndpoint",
            vpc=self._vpc,
            service=ec2.InterfaceVpcEndpointAwsService.CLOUDWATCH_LOGS,
            subnets=ec2.SubnetSelection(
                subnet_type=ec2.SubnetType.PRIVATE_WITH_EGRESS,
            ),
            security_groups=[self._endpoints_sg],
            private_dns_enabled=True,
        )

        # CloudWatch Monitoring
        self._cloudwatch_monitoring_endpoint = ec2.InterfaceVpcEndpoint(
            self,
            "CloudWatchMonitoringEndpoint",
            vpc=self._vpc,
            service=ec2.InterfaceVpcEndpointAwsService.CLOUDWATCH,
            subnets=ec2.SubnetSelection(
                subnet_type=ec2.SubnetType.PRIVATE_WITH_EGRESS,
            ),
            security_groups=[self._endpoints_sg],
            private_dns_enabled=True,
        )

        # OpenSearch Serverless — AOSS may not support all AZs.
        # Use lookup_supported_azs=True so CDK auto-filters to supported AZs
        # at deploy time.  In test/synth without real account context the
        # lookup is skipped and all private subnets are used.
        self._opensearch_endpoint = ec2.InterfaceVpcEndpoint(
            self,
            "OpenSearchServerlessEndpoint",
            vpc=self._vpc,
            service=ec2.InterfaceVpcEndpointService(
                f"com.amazonaws.{self.region}.aoss",
            ),
            subnets=ec2.SubnetSelection(
                subnet_type=ec2.SubnetType.PRIVATE_WITH_EGRESS,
            ),
            security_groups=[self._endpoints_sg],
            private_dns_enabled=True,
            lookup_supported_azs=True,
        )

        # AgentCore Data Plane (Runtime, Memory, Built-in Tools, Identity)
        # Service name: com.amazonaws.{region}.bedrock-agentcore
        # Ref: https://docs.aws.amazon.com/bedrock-agentcore/latest/devguide/vpc-interface-endpoints.html
        self._agentcore_data_endpoint = ec2.InterfaceVpcEndpoint(
            self,
            "AgentCoreDataEndpoint",
            vpc=self._vpc,
            service=ec2.InterfaceVpcEndpointService(
                f"com.amazonaws.{self.region}.bedrock-agentcore",
            ),
            subnets=ec2.SubnetSelection(
                subnet_type=ec2.SubnetType.PRIVATE_WITH_EGRESS,
            ),
            security_groups=[self._endpoints_sg],
            private_dns_enabled=True,
        )

        # AgentCore Gateway
        # Service name: com.amazonaws.{region}.bedrock-agentcore.gateway
        # Only supports us-east-1b, 1c, 1d — use lookup_supported_azs
        self._agentcore_gateway_endpoint = ec2.InterfaceVpcEndpoint(
            self,
            "AgentCoreGatewayEndpoint",
            vpc=self._vpc,
            service=ec2.InterfaceVpcEndpointService(
                f"com.amazonaws.{self.region}.bedrock-agentcore.gateway",
            ),
            subnets=ec2.SubnetSelection(
                subnet_type=ec2.SubnetType.PRIVATE_WITH_EGRESS,
            ),
            security_groups=[self._endpoints_sg],
            private_dns_enabled=True,
            lookup_supported_azs=True,
        )

        # --- VPC Gateway Endpoints — Req 9.10 ---

        self._dynamodb_endpoint = ec2.GatewayVpcEndpoint(
            self,
            "DynamoDbEndpoint",
            vpc=self._vpc,
            service=ec2.GatewayVpcEndpointAwsService.DYNAMODB,
            subnets=[
                ec2.SubnetSelection(
                    subnet_type=ec2.SubnetType.PRIVATE_WITH_EGRESS,
                ),
            ],
        )

        self._s3_endpoint = ec2.GatewayVpcEndpoint(
            self,
            "S3Endpoint",
            vpc=self._vpc,
            service=ec2.GatewayVpcEndpointAwsService.S3,
            subnets=[
                ec2.SubnetSelection(
                    subnet_type=ec2.SubnetType.PRIVATE_WITH_EGRESS,
                ),
            ],
        )

        # --- VPC Endpoint Policies ---
        # Restrict Interface Endpoints to only allow calls from this VPC's
        # principals.  This limits the blast radius if credentials leak.

        _vpc_only_policy = iam.PolicyStatement(
            principals=[iam.AnyPrincipal()],
            actions=["*"],
            resources=["*"],
            conditions={
                "StringEquals": {"aws:SourceVpc": self._vpc.vpc_id},
            },
        )

        for ep in [
            self._bedrock_endpoint,
            self._cloudwatch_logs_endpoint,
            self._cloudwatch_monitoring_endpoint,
            self._opensearch_endpoint,
            self._agentcore_data_endpoint,
        ]:
            ep.add_to_policy(_vpc_only_policy)

        # AgentCore Gateway uses OAuth (Bearer token) for inbound auth,
        # so the endpoint policy principal must be "*" per AWS docs.
        self._agentcore_gateway_endpoint.add_to_policy(
            iam.PolicyStatement(
                principals=[iam.AnyPrincipal()],
                actions=["*"],
                resources=["*"],
            )
        )

        # Gateway Endpoint policies — restrict DynamoDB to account tables,
        # S3 to account buckets.
        self._dynamodb_endpoint.add_to_policy(
            iam.PolicyStatement(
                principals=[iam.AnyPrincipal()],
                actions=[
                    "dynamodb:GetItem",
                    "dynamodb:PutItem",
                    "dynamodb:UpdateItem",
                    "dynamodb:DeleteItem",
                    "dynamodb:Query",
                    "dynamodb:Scan",
                    "dynamodb:BatchGetItem",
                    "dynamodb:BatchWriteItem",
                ],
                resources=[
                    f"arn:aws:dynamodb:{self.region}:{self.account}:table/agentcoredemo*",
                ],
            )
        )

        self._s3_endpoint.add_to_policy(
            iam.PolicyStatement(
                principals=[iam.AnyPrincipal()],
                actions=[
                    "s3:GetObject",
                    "s3:PutObject",
                    "s3:DeleteObject",
                    "s3:ListBucket",
                    "s3:GetBucketLocation",
                ],
                resources=[
                    "arn:aws:s3:::agentcoredemo*",
                    "arn:aws:s3:::agentcoredemo*/*",
                ],
            )
        )

        # --- Tags ---
        cdk.Tags.of(self).add("Project", "AgentCoreDemoPlatform")
        cdk.Tags.of(self).add("Stack", "Network")

    # --- Exposed properties for cross-stack references ---

    @property
    def vpc(self) -> ec2.IVpc:
        """The VPC created by this stack."""
        return self._vpc

    @property
    def private_subnets(self) -> list[ec2.ISubnet]:
        """Private subnets (PRIVATE_WITH_EGRESS) for Lambda placement."""
        return self._vpc.private_subnets

    @property
    def public_subnets(self) -> list[ec2.ISubnet]:
        """Public subnets."""
        return self._vpc.public_subnets

    @property
    def vpc_endpoints_security_group(self) -> ec2.ISecurityGroup:
        """Security group attached to all VPC Interface Endpoints."""
        return self._endpoints_sg
