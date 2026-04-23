"""FrontendStack — S3 static hosting, CloudFront distribution with OAC.

Creates a CloudFront distribution that serves the React SPA from S3
and proxies API requests to the Regional API Gateway. CloudFront is
the only public entry point to the application.

Requirements:
  9.7:  CloudFront as only public entry; API Gateway Regional + WAF
  10.2: CDK defines all AWS resources including CloudFront
"""

from constructs import Construct
import aws_cdk as cdk
from aws_cdk import (
    aws_apigateway as apigw,
    aws_cloudfront as cloudfront,
    aws_cloudfront_origins as origins,
    aws_iam as iam,
    aws_s3 as s3,
    aws_s3_deployment as s3deploy,
)


class FrontendStack(cdk.Stack):
    """CloudFront + S3 static hosting for the React SPA."""

    def __init__(
        self,
        scope: Construct,
        construct_id: str,
        *,
        frontend_bucket_name: str,
        frontend_bucket_arn: str,
        api: apigw.RestApi,
        **kwargs,
    ) -> None:
        super().__init__(scope, construct_id, **kwargs)

        # Import the bucket by name to avoid cross-stack cyclic references
        frontend_bucket = s3.Bucket.from_bucket_attributes(
            self, "ImportedFrontendBucket",
            bucket_name=frontend_bucket_name,
            bucket_arn=frontend_bucket_arn,
        )

        # ------------------------------------------------------------------
        # CloudFront Origin Access Control (OAC) for S3
        # ------------------------------------------------------------------
        oac = cloudfront.S3OriginAccessControl(
            self,
            "FrontendOAC",
            description="OAC for AgentCore Demo frontend S3 bucket",
        )

        # ------------------------------------------------------------------
        # S3 Origin (with OAC)
        # ------------------------------------------------------------------
        s3_origin = origins.S3BucketOrigin.with_origin_access_control(
            frontend_bucket,
            origin_access_control=oac,
        )

        # ------------------------------------------------------------------
        # API Gateway Origin
        # API URL format: https://{id}.execute-api.{region}.amazonaws.com/{stage}/
        # ------------------------------------------------------------------
        api_domain = cdk.Fn.select(
            2, cdk.Fn.split("/", api.url)
        )
        api_stage = api.deployment_stage.stage_name

        api_origin = origins.HttpOrigin(
            domain_name=api_domain,
            origin_path=f"/{api_stage}",
            custom_headers={
                "X-Origin-Verify": "agentcore-demo-verify-token",
            },
            protocol_policy=cloudfront.OriginProtocolPolicy.HTTPS_ONLY,
        )

        # ------------------------------------------------------------------
        # CloudFront Distribution
        # ------------------------------------------------------------------
        self._distribution = cloudfront.Distribution(
            self,
            "FrontendDistribution",
            comment="AgentCore Demo Platform",
            default_root_object="index.html",
            default_behavior=cloudfront.BehaviorOptions(
                origin=s3_origin,
                viewer_protocol_policy=cloudfront.ViewerProtocolPolicy.REDIRECT_TO_HTTPS,
                cache_policy=cloudfront.CachePolicy.CACHING_OPTIMIZED,
                allowed_methods=cloudfront.AllowedMethods.ALLOW_GET_HEAD,
            ),
            additional_behaviors={
                "/api/*": cloudfront.BehaviorOptions(
                    origin=api_origin,
                    viewer_protocol_policy=cloudfront.ViewerProtocolPolicy.REDIRECT_TO_HTTPS,
                    cache_policy=cloudfront.CachePolicy.CACHING_DISABLED,
                    origin_request_policy=cloudfront.OriginRequestPolicy.ALL_VIEWER_EXCEPT_HOST_HEADER,
                    allowed_methods=cloudfront.AllowedMethods.ALLOW_ALL,
                ),
            },
            # SPA fallback: return index.html for 403/404 (client-side routing)
            error_responses=[
                cloudfront.ErrorResponse(
                    http_status=403,
                    response_http_status=200,
                    response_page_path="/index.html",
                    ttl=cdk.Duration.seconds(0),
                ),
                cloudfront.ErrorResponse(
                    http_status=404,
                    response_http_status=200,
                    response_page_path="/index.html",
                    ttl=cdk.Duration.seconds(0),
                ),
            ],
        )

        # ------------------------------------------------------------------
        # Grant CloudFront OAC read access to the S3 bucket.
        # Use CfnBucketPolicy in this stack to avoid cross-stack cycles.
        # ------------------------------------------------------------------
        s3.CfnBucketPolicy(
            self,
            "FrontendBucketOACPolicy",
            bucket=frontend_bucket_name,
            policy_document=iam.PolicyDocument(
                statements=[
                    iam.PolicyStatement(
                        sid="AllowCloudFrontOAC",
                        effect=iam.Effect.ALLOW,
                        principals=[iam.ServicePrincipal("cloudfront.amazonaws.com")],
                        actions=["s3:GetObject"],
                        resources=[f"{frontend_bucket_arn}/*"],
                        conditions={
                            "StringEquals": {
                                "AWS:SourceArn": cdk.Fn.join("", [
                                    f"arn:aws:cloudfront::{self.account}:distribution/",
                                    self._distribution.distribution_id,
                                ]),
                            },
                        },
                    ),
                    # Preserve the original deny policy from DataStack
                    iam.PolicyStatement(
                        sid="DenyNonAccountAccess",
                        effect=iam.Effect.DENY,
                        principals=[iam.AnyPrincipal()],
                        actions=["s3:GetObject"],
                        resources=[f"{frontend_bucket_arn}/*"],
                        conditions={
                            "StringNotEquals": {
                                "aws:PrincipalAccount": self.account,
                            },
                        },
                    ),
                ],
            ),
        )

        # ------------------------------------------------------------------
        # Deploy frontend build artifacts to S3
        # ------------------------------------------------------------------
        s3deploy.BucketDeployment(
            self,
            "DeployFrontend",
            sources=[s3deploy.Source.asset("frontend/dist")],
            destination_bucket=frontend_bucket,
            distribution=self._distribution,
            distribution_paths=["/*"],
        )

        # ------------------------------------------------------------------
        # Tags & Outputs
        # ------------------------------------------------------------------
        cdk.Tags.of(self).add("Project", "AgentCoreDemoPlatform")
        cdk.Tags.of(self).add("Stack", "Frontend")

        cdk.CfnOutput(
            self, "CloudFrontDomainName",
            value=self._distribution.distribution_domain_name,
            description="CloudFront distribution domain name",
        )
        cdk.CfnOutput(
            self, "CloudFrontDistributionId",
            value=self._distribution.distribution_id,
            description="CloudFront distribution ID",
        )
        cdk.CfnOutput(
            self, "CloudFrontUrl",
            value=f"https://{self._distribution.distribution_domain_name}",
            description="CloudFront URL for the frontend",
        )

    @property
    def distribution(self) -> cloudfront.Distribution:
        """The CloudFront distribution."""
        return self._distribution
