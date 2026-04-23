"""KbStack - Bedrock Knowledge Base with AOSS vector index.

Deployed as a separate stack after DataStack so that AOSS data access
policies have time to propagate before the vector index and KB are created.

The stack creates:
  1. CfnIndex (vector index in the AOSS collection)
  2. AWS::Bedrock::KnowledgeBase
  3. AWS::Bedrock::DataSource (S3)

Requirements:
  3.3: Knowledge Chat Agent uses Bedrock Knowledge Base for RAG
"""

from constructs import Construct
import aws_cdk as cdk
from aws_cdk import (
    aws_iam as iam,
    aws_opensearchserverless as aoss,
    aws_s3 as s3,
)


class KbStack(cdk.Stack):
    """Bedrock Knowledge Base backed by AOSS vector store."""

    def __init__(
        self,
        scope: Construct,
        construct_id: str,
        *,
        aoss_collection_arn: str,
        aoss_collection_endpoint: str,
        aoss_collection_name: str,
        kb_role: iam.IRole,
        kb_docs_bucket: s3.IBucket,
        **kwargs,
    ) -> None:
        super().__init__(scope, construct_id, **kwargs)

        _prefix = self.stack_name.lower().replace("-", "")

        # 1. Create vector index in AOSS collection
        _aoss_index = aoss.CfnIndex(
            self, "AossVectorIndex",
            collection_endpoint=aoss_collection_endpoint,
            index_name="bedrock-kb-index",
            settings=aoss.CfnIndex.IndexSettingsProperty(
                index=aoss.CfnIndex.IndexProperty(
                    knn=True,
                ),
            ),
            mappings=aoss.CfnIndex.MappingsProperty(
                properties={
                    "embedding": aoss.CfnIndex.PropertyMappingProperty(
                        type="knn_vector",
                        dimension=1024,
                        method=aoss.CfnIndex.MethodProperty(
                            engine="faiss",
                            space_type="l2",
                            name="hnsw",
                        ),
                    ),
                    "text": aoss.CfnIndex.PropertyMappingProperty(type="text"),
                    "metadata": aoss.CfnIndex.PropertyMappingProperty(type="text"),
                    "AMAZON_BEDROCK_TEXT_CHUNK": aoss.CfnIndex.PropertyMappingProperty(type="text"),
                    "AMAZON_BEDROCK_METADATA": aoss.CfnIndex.PropertyMappingProperty(type="text"),
                },
            ),
        )

        # 2. Bedrock Knowledge Base
        self._knowledge_base = cdk.CfnResource(
            self, "BedrockKnowledgeBase",
            type="AWS::Bedrock::KnowledgeBase",
            properties={
                "Name": f"{_prefix}-knowledge-base",
                "Description": "Knowledge base for Knowledge Chat Agent - RAG over demo documents",
                "RoleArn": kb_role.role_arn,
                "KnowledgeBaseConfiguration": {
                    "Type": "VECTOR",
                    "VectorKnowledgeBaseConfiguration": {
                        "EmbeddingModelArn": f"arn:aws:bedrock:{cdk.Aws.REGION}::foundation-model/amazon.titan-embed-text-v2:0",
                    },
                },
                "StorageConfiguration": {
                    "Type": "OPENSEARCH_SERVERLESS",
                    "OpensearchServerlessConfiguration": {
                        "CollectionArn": aoss_collection_arn,
                        "VectorIndexName": "bedrock-kb-index",
                        "FieldMapping": {
                            "VectorField": "embedding",
                            "TextField": "text",
                            "MetadataField": "metadata",
                        },
                    },
                },
            },
        )
        self._knowledge_base.add_dependency(_aoss_index)

        # 3. S3 Data Source
        self._kb_data_source = cdk.CfnResource(
            self, "BedrockKbDataSource",
            type="AWS::Bedrock::DataSource",
            properties={
                "Name": f"{_prefix}-s3-source",
                "Description": "S3 data source - demo documents from KB docs bucket",
                "KnowledgeBaseId": self._knowledge_base.ref,
                "DataSourceConfiguration": {
                    "Type": "S3",
                    "S3Configuration": {
                        "BucketArn": kb_docs_bucket.bucket_arn,
                    },
                },
            },
        )
        self._kb_data_source.add_dependency(self._knowledge_base)

        # Tags & Outputs
        cdk.Tags.of(self).add("Project", "AgentCoreDemoPlatform")
        cdk.Tags.of(self).add("Stack", "Kb")

        cdk.CfnOutput(self, "KnowledgeBaseId",
                       value=self._knowledge_base.ref,
                       description="Bedrock Knowledge Base ID")

    @property
    def knowledge_base_id(self) -> str:
        return self._knowledge_base.ref
