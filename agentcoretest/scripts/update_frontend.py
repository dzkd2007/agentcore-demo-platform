"""Upload built frontend to S3 and invalidate CloudFront."""

import os
import mimetypes
import boto3

REGION = "us-east-1"
DIST_DIR = os.path.join(os.path.dirname(__file__), "..", "frontend", "dist")
CF_DIST_ID = "<CLOUDFRONT_DIST_ID>"

# Find the S3 bucket from CloudFormation
cf = boto3.client("cloudformation", region_name=REGION)
resp = cf.list_stack_resources(StackName="AgentCoreDemoFrontend")
bucket_name = None
for r in resp["StackResourceSummaries"]:
    if r["ResourceType"] == "AWS::S3::BucketPolicy":
        bucket_name = r["PhysicalResourceId"]
        break

if not bucket_name:
    print("ERROR: Could not find frontend S3 bucket")
    exit(1)

print(f"Uploading to s3://{bucket_name}/")

s3 = boto3.client("s3", region_name=REGION)
count = 0
for root, dirs, files in os.walk(DIST_DIR):
    for f in files:
        full = os.path.join(root, f)
        key = os.path.relpath(full, DIST_DIR)
        content_type = mimetypes.guess_type(full)[0] or "application/octet-stream"
        s3.upload_file(full, bucket_name, key, ExtraArgs={"ContentType": content_type})
        count += 1

print(f"Uploaded {count} files")

# Invalidate CloudFront
cfr = boto3.client("cloudfront", region_name=REGION)
cfr.create_invalidation(
    DistributionId=CF_DIST_ID,
    InvalidationBatch={
        "Paths": {"Quantity": 1, "Items": ["/*"]},
        "CallerReference": str(count),
    },
)
print("CloudFront invalidation created")
print("Done!")
