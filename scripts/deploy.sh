#!/usr/bin/env bash
# Deploy the Pass Open? backend to AWS with SAM (API Gateway, Lambda, DynamoDB,
# EventBridge Scheduler, Bedrock), then put the web page on Vercel.
# WITH_CDN=true hosts the page on S3 + CloudFront instead (needs a verified account).
set -euo pipefail
cd "$(dirname "$0")/.."

REGION="${AWS_REGION:-ap-south-1}"
STACK="${STACK_NAME:-pass-open}"
WITH_CDN="${WITH_CDN:-false}"

sam validate --lint --region "$REGION"
sam build --use-container
sam deploy \
  --stack-name "$STACK" \
  --region "$REGION" \
  --resolve-s3 \
  --capabilities CAPABILITY_IAM \
  --no-confirm-changeset \
  --no-fail-on-empty-changeset \
  --parameter-overrides "BedrockModelId=${BEDROCK_MODEL_ID:-apac.amazon.nova-lite-v1:0}" "WithCdn=$WITH_CDN"

out() {
  aws cloudformation describe-stacks --stack-name "$STACK" --region "$REGION" \
    --query "Stacks[0].Outputs[?OutputKey=='$1'].OutputValue" --output text
}
API=$(out ApiUrl)

# Load the sample day and the first live forecast.
curl -fsS -H 'content-type: application/json' -X POST "$API/api/demo/reset" -d '{"mode":"demo"}' >/dev/null
curl -fsS -H 'content-type: application/json' -X POST "$API/api/refresh" -d '{}' >/dev/null || true

if [ "$WITH_CDN" = "true" ]; then
  echo 'window.PASSOPEN_API = "";' > frontend/config.js   # same-origin /api via CloudFront
  aws s3 sync frontend/ "s3://$(out SiteBucketName)/" --delete --region "$REGION"
  aws cloudfront create-invalidation --distribution-id "$(out DistributionId)" --paths "/*" >/dev/null
  echo "Pass Open? is live at: $(out SiteUrl)"
else
  echo "window.PASSOPEN_API = \"$API\";" > frontend/config.js
  (cd frontend && vercel deploy --prod --yes)
  echo "API: $API"
fi
