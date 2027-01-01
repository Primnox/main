#!/usr/bin/env bash
# Puts the function on AWS, or the newest version of it: run build.sh first. Everything it makes is in stack.yaml, and goes with
#   aws cloudformation delete-stack --stack-name primnox-files        (and the bucket, by hand)
set -euo pipefail
cd "$(dirname "$0")"
export AWS_PROFILE="${PROFILE:-primnox}" AWS_REGION="${REGION:-ap-south-2}" AWS_PAGER=""
OUT="${OUT:-build}"
ACCOUNT=$(aws sts get-caller-identity --query Account --output text)
BUCKET="primnox-files-$ACCOUNT-$AWS_REGION"
if ! aws s3api head-bucket --bucket "$BUCKET" 2>/dev/null; then
  aws s3api create-bucket --bucket "$BUCKET" --create-bucket-configuration "LocationConstraint=$AWS_REGION" >/dev/null
  aws s3api put-public-access-block --bucket "$BUCKET" --public-access-block-configuration BlockPublicAcls=true,IgnorePublicAcls=true,BlockPublicPolicy=true,RestrictPublicBuckets=true
fi
# Its own name for each content: CloudFormation sees a new version by that.
KEY="files-$(sha256sum "$OUT/files.zip" | cut -c1-16).zip"
aws s3api head-object --bucket "$BUCKET" --key "$KEY" >/dev/null 2>&1 || aws s3 cp --only-show-errors "$OUT/files.zip" "s3://$BUCKET/$KEY"
aws cloudformation deploy --stack-name primnox-files --template-file stack.yaml --capabilities CAPABILITY_NAMED_IAM --no-fail-on-empty-changeset --parameter-overrides "Bucket=$BUCKET" "Key=$KEY"
