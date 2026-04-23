"""AuthStack — Cognito authentication resources.

Creates Cognito User Pool, User Pool Client, user groups (admin, user),
and default users (admin, user) assigned to their respective groups.

Requirements:
  9.1: Web Portal integrates Cognito Auth for user login
  9.2: API Gateway uses Cognito Authorizer for all API requests
  9.3: Create two default users: admin (full permissions), user (Agent-only)
  9.4: Create two user groups: admin and user
"""

from constructs import Construct
import aws_cdk as cdk
from aws_cdk import (
    aws_cognito as cognito,
    custom_resources as cr,
    aws_iam as iam,
)


class AuthStack(cdk.Stack):
    """Cognito authentication infrastructure for AgentCore Demo Platform."""

    def __init__(
        self,
        scope: Construct,
        construct_id: str,
        **kwargs,
    ) -> None:
        super().__init__(scope, construct_id, **kwargs)

        # --- Cognito User Pool ---
        self._user_pool = cognito.UserPool(
            self,
            "AgentCoreUserPool",
            user_pool_name="agentcore-demo-user-pool",
            self_sign_up_enabled=False,
            sign_in_aliases=cognito.SignInAliases(username=True, email=True),
            auto_verify=cognito.AutoVerifiedAttrs(email=True),
            password_policy=cognito.PasswordPolicy(
                min_length=8,
                require_lowercase=True,
                require_uppercase=True,
                require_digits=True,
                require_symbols=False,
            ),
            account_recovery=cognito.AccountRecovery.EMAIL_ONLY,
            removal_policy=cdk.RemovalPolicy.DESTROY,
        )

        # --- User Pool Client (Web — interactive login) ---
        self._user_pool_client = self._user_pool.add_client(
            "AgentCoreWebClient",
            user_pool_client_name="agentcore-demo-web-client",
            auth_flows=cognito.AuthFlow(
                user_password=True,
                user_srp=True,
            ),
            prevent_user_existence_errors=True,
        )

        # --- Resource Server for OAuth 2LO scopes (Req 4.2) ---
        self._resource_server = self._user_pool.add_resource_server(
            "AgentCoreGatewayResourceServer",
            identifier="agentcore-gateway",
            scopes=[
                cognito.ResourceServerScope(
                    scope_name="tools.invoke",
                    scope_description="Invoke tools via AgentCore Gateway",
                ),
            ],
        )

        # --- Machine-to-Machine Client (OAuth 2LO client_credentials) ---
        # Used by E-Commerce Agent → AgentCore Gateway inbound auth.
        self._m2m_client = self._user_pool.add_client(
            "AgentCoreM2MClient",
            user_pool_client_name="agentcore-demo-m2m-client",
            generate_secret=True,
            auth_flows=cognito.AuthFlow(
                user_password=False,
                user_srp=False,
            ),
            o_auth=cognito.OAuthSettings(
                flows=cognito.OAuthFlows(client_credentials=True),
                scopes=[
                    cognito.OAuthScope.resource_server(
                        self._resource_server,
                        cognito.ResourceServerScope(
                            scope_name="tools.invoke",
                            scope_description="Invoke tools via AgentCore Gateway",
                        ),
                    ),
                ],
            ),
        )

        # Cognito requires a domain for the /oauth2/token endpoint
        self._user_pool_domain = self._user_pool.add_domain(
            "AgentCoreDomain",
            cognito_domain=cognito.CognitoDomainOptions(
                domain_prefix=f"agentcore-demo-{cdk.Aws.ACCOUNT_ID}",
            ),
        )

        # --- User Groups (Req 9.4) ---
        self._admin_group = cognito.CfnUserPoolGroup(
            self,
            "AdminGroup",
            user_pool_id=self._user_pool.user_pool_id,
            group_name="admin",
            description="Administrators with full platform access",
            precedence=0,
        )

        self._user_group = cognito.CfnUserPoolGroup(
            self,
            "UserGroup",
            user_pool_id=self._user_pool.user_pool_id,
            group_name="user",
            description="Regular users with Agent-only access",
            precedence=1,
        )

        # --- Default Users (Req 9.3) ---
        # Temporary password — users must change on first login
        temp_password = "TempPass1234!"

        # Admin user
        admin_user = cr.AwsCustomResource(
            self,
            "CreateAdminUser",
            on_create=cr.AwsSdkCall(
                service="CognitoIdentityServiceProvider",
                action="adminCreateUser",
                parameters={
                    "UserPoolId": self._user_pool.user_pool_id,
                    "Username": "admin",
                    "TemporaryPassword": temp_password,
                    "UserAttributes": [
                        {"Name": "email", "Value": "admin@example.com"},
                        {"Name": "email_verified", "Value": "true"},
                    ],
                    "MessageAction": "SUPPRESS",
                },
                physical_resource_id=cr.PhysicalResourceId.of("admin-user"),
            ),
            on_delete=cr.AwsSdkCall(
                service="CognitoIdentityServiceProvider",
                action="adminDeleteUser",
                parameters={
                    "UserPoolId": self._user_pool.user_pool_id,
                    "Username": "admin",
                },
            ),
            policy=cr.AwsCustomResourcePolicy.from_statements([
                iam.PolicyStatement(
                    actions=[
                        "cognito-idp:AdminCreateUser",
                        "cognito-idp:AdminDeleteUser",
                    ],
                    resources=[self._user_pool.user_pool_arn],
                ),
            ]),
        )

        # Add admin user to admin group
        admin_group_membership = cr.AwsCustomResource(
            self,
            "AddAdminToGroup",
            on_create=cr.AwsSdkCall(
                service="CognitoIdentityServiceProvider",
                action="adminAddUserToGroup",
                parameters={
                    "UserPoolId": self._user_pool.user_pool_id,
                    "Username": "admin",
                    "GroupName": "admin",
                },
                physical_resource_id=cr.PhysicalResourceId.of(
                    "admin-group-membership"
                ),
            ),
            on_delete=cr.AwsSdkCall(
                service="CognitoIdentityServiceProvider",
                action="adminRemoveUserFromGroup",
                parameters={
                    "UserPoolId": self._user_pool.user_pool_id,
                    "Username": "admin",
                    "GroupName": "admin",
                },
            ),
            policy=cr.AwsCustomResourcePolicy.from_statements([
                iam.PolicyStatement(
                    actions=[
                        "cognito-idp:AdminAddUserToGroup",
                        "cognito-idp:AdminRemoveUserFromGroup",
                    ],
                    resources=[self._user_pool.user_pool_arn],
                ),
            ]),
        )
        admin_group_membership.node.add_dependency(admin_user)
        admin_group_membership.node.add_dependency(self._admin_group)

        # Regular user
        regular_user = cr.AwsCustomResource(
            self,
            "CreateRegularUser",
            on_create=cr.AwsSdkCall(
                service="CognitoIdentityServiceProvider",
                action="adminCreateUser",
                parameters={
                    "UserPoolId": self._user_pool.user_pool_id,
                    "Username": "user",
                    "TemporaryPassword": temp_password,
                    "UserAttributes": [
                        {"Name": "email", "Value": "user@example.com"},
                        {"Name": "email_verified", "Value": "true"},
                    ],
                    "MessageAction": "SUPPRESS",
                },
                physical_resource_id=cr.PhysicalResourceId.of("regular-user"),
            ),
            on_delete=cr.AwsSdkCall(
                service="CognitoIdentityServiceProvider",
                action="adminDeleteUser",
                parameters={
                    "UserPoolId": self._user_pool.user_pool_id,
                    "Username": "user",
                },
            ),
            policy=cr.AwsCustomResourcePolicy.from_statements([
                iam.PolicyStatement(
                    actions=[
                        "cognito-idp:AdminCreateUser",
                        "cognito-idp:AdminDeleteUser",
                    ],
                    resources=[self._user_pool.user_pool_arn],
                ),
            ]),
        )

        # Add regular user to user group
        user_group_membership = cr.AwsCustomResource(
            self,
            "AddUserToGroup",
            on_create=cr.AwsSdkCall(
                service="CognitoIdentityServiceProvider",
                action="adminAddUserToGroup",
                parameters={
                    "UserPoolId": self._user_pool.user_pool_id,
                    "Username": "user",
                    "GroupName": "user",
                },
                physical_resource_id=cr.PhysicalResourceId.of(
                    "user-group-membership"
                ),
            ),
            on_delete=cr.AwsSdkCall(
                service="CognitoIdentityServiceProvider",
                action="adminRemoveUserFromGroup",
                parameters={
                    "UserPoolId": self._user_pool.user_pool_id,
                    "Username": "user",
                    "GroupName": "user",
                },
            ),
            policy=cr.AwsCustomResourcePolicy.from_statements([
                iam.PolicyStatement(
                    actions=[
                        "cognito-idp:AdminAddUserToGroup",
                        "cognito-idp:AdminRemoveUserFromGroup",
                    ],
                    resources=[self._user_pool.user_pool_arn],
                ),
            ]),
        )
        user_group_membership.node.add_dependency(regular_user)
        user_group_membership.node.add_dependency(self._user_group)

        # --- Tags ---
        cdk.Tags.of(self).add("Project", "AgentCoreDemoPlatform")
        cdk.Tags.of(self).add("Stack", "Auth")

        # --- Outputs ---
        cdk.CfnOutput(
            self,
            "UserPoolId",
            value=self._user_pool.user_pool_id,
            description="Cognito User Pool ID",
        )
        cdk.CfnOutput(
            self,
            "UserPoolClientId",
            value=self._user_pool_client.user_pool_client_id,
            description="Cognito User Pool Client ID (web)",
        )
        cdk.CfnOutput(
            self,
            "M2MClientId",
            value=self._m2m_client.user_pool_client_id,
            description="Cognito M2M Client ID (OAuth 2LO client_credentials)",
        )
        cdk.CfnOutput(
            self,
            "CognitoDomain",
            value=self._user_pool_domain.domain_name,
            description="Cognito domain prefix for /oauth2/token endpoint",
        )

    # --- Exposed properties for cross-stack references ---

    @property
    def user_pool(self) -> cognito.IUserPool:
        """The Cognito User Pool."""
        return self._user_pool

    @property
    def user_pool_client(self) -> cognito.UserPoolClient:
        """The Cognito User Pool Client (web — interactive login)."""
        return self._user_pool_client

    @property
    def m2m_client(self) -> cognito.UserPoolClient:
        """The Cognito M2M Client (OAuth 2LO client_credentials)."""
        return self._m2m_client

    @property
    def user_pool_domain(self) -> cognito.UserPoolDomain:
        """The Cognito User Pool domain (needed for /oauth2/token endpoint)."""
        return self._user_pool_domain
