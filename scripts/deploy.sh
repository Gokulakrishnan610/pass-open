#!/usr/bin/env bash
# Build and deploy Pass Open? to AWS with the SAM CLI, then upload the web page.
set -euo pipefail
cd "$(dirname "$0")/.."

REGION="${AWS_REGION:-ap-south-1}"
STACK="${STACK_NAME:-pass-open}"

sam validate --lint --region "$REGION"
sam build --use-container
sam deploy \
  --stack-name "$STACK" \
  --region "$REGION" \
  --resolve-s3 \
  --capabilities CAPABILITY_IAM \
  --no-confirm-changeset \
  --no-fail-on-empty-changeset \
  --parameter-overrides "BedrockModelId=${BEDROCK_MODEL_ID:-apac.amazon.nova-lite-v1:0}"

out() {
  aws cloudformation describe-stacks --stack-name "$STACK" --region "$REGION" \
    --query "Stacks[0].Outputs[?OutputKey=='$1'].OutputValue" --output text
}
BUCKET=$(out SiteBucketName)
DIST=$(out DistributionId)
SITE=$(out SiteUrl)

# The page calls /api on the same CloudFront address, so no API URL is needed.
aws s3 sync frontend/ "s3://$BUCKET/" --delete --region "$REGION"
aws cloudfront create-invalidation --distribution-id "$DIST" --paths "/*" >/dev/null

# Load the sample day and the first live forecast.
curl -fsS -X POST "$(out ApiUrl)/api/demo/reset" -d '{"mode":"demo"}' >/dev/null
curl -fsS -X POST "$(out ApiUrl)/api/refresh" -d '{}' >/dev/null || true

echo "Pass Open? is live at: $SITE"
