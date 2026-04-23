"""Force deploy frontend: upload with cache-control headers + invalidate."""

import os
import time
import mimetypes
import boto3

REGION = "us-east-1"
DIST_DIR = os.path.join(os.path.dirname(__file__), "..", "frontend", "dist")
BUCKET = "agentcoredemodata-frontend"
CF_DIST_ID = "<CLOUDFRONT_DIST_ID>"

s3 = boto3.client("s3", region_name=REGION)
cfr = boto3.client("cloudfront", region_name=REGION)

# Upload with no-cache for index.html, long cache for hashed assets
count = 0
for root, dirs, files in os.walk(DIST_DIR):
    for f in files:
        full = os.path.join(root, f)
        key = os.path.relpath(full, DIST_DIR)
        ct = mimetypes.guess_type(full)[0] or "application/octet-stream"

        # index.html should never be cached
        if key == "index.html":
            cc = "no-cache, no-store, must-revalidate"
        else:
            cc = "public, max-age=31536000, immutable"

        s3.upload_file(
            full, BUCKET, key,
            ExtraArgs={"ContentType": ct, "CacheControl": cc},
        )
        count += 1
        print(f"  {key} ({ct}, {cc[:20]}...)")

print(f"\nUploaded {count} files")

# Invalidate everything
ref = str(int(time.time()))
cfr.create_invalidation(
    DistributionId=CF_DIST_ID,
    InvalidationBatch={
        "Paths": {"Quantity": 1, "Items": ["/*"]},
        "CallerReference": ref,
    },
)
print(f"CloudFront invalidation created (ref={ref})")
print("Wait 1-2 min then hard refresh (Cmd+Shift+R)")
