#!/bin/sh
# Builds the machine that makes files, on AWS (README.md). Needs the AWS command line, signed in: PROFILE=primnox web/machine/build.sh
# Makes what isn't there yet, a private bucket and a role that can only read it, and then a new version of the image.
set -eu
cd "$(dirname "$0")"
REGION=${REGION:-ap-southeast-1}            # Singapore, beside the server on Render
PROFILE=${PROFILE:-primnox}
NAME=primnox-files
aws() { command aws --profile "$PROFILE" --region "$REGION" --no-cli-pager "$@"; }
ACCOUNT=$(aws sts get-caller-identity --query Account --output text)
BUCKET=primnox-build-$ACCOUNT
ROLE=arn:aws:iam::$ACCOUNT:role/primnox-image-build
IMAGE=arn:aws:lambda:$REGION:$ACCOUNT:microvm-image:$NAME

aws s3api head-bucket --bucket "$BUCKET" 2>/dev/null || {
  aws s3api create-bucket --bucket "$BUCKET" --create-bucket-configuration "LocationConstraint=$REGION" >/dev/null
  aws s3api put-public-access-block --bucket "$BUCKET" --public-access-block-configuration BlockPublicAcls=true,IgnorePublicAcls=true,BlockPublicPolicy=true,RestrictPublicBuckets=true
  aws s3api put-bucket-lifecycle-configuration --bucket "$BUCKET" --lifecycle-configuration '{"Rules":[{"ID":"old","Status":"Enabled","Filter":{},"Expiration":{"Days":30}}]}' >/dev/null
}
aws iam get-role --role-name primnox-image-build >/dev/null 2>&1 || {
  aws iam create-role --role-name primnox-image-build --description "Lets Lambda read what a Primnox machine is built from" --assume-role-policy-document \
    "{\"Version\":\"2012-10-17\",\"Statement\":[{\"Effect\":\"Allow\",\"Principal\":{\"Service\":\"lambda.amazonaws.com\"},\"Action\":\"sts:AssumeRole\",\"Condition\":{\"StringEquals\":{\"aws:SourceAccount\":\"$ACCOUNT\"}}}]}" >/dev/null
  aws iam put-role-policy --role-name primnox-image-build --policy-name build --policy-document \
    "{\"Version\":\"2012-10-17\",\"Statement\":[{\"Effect\":\"Allow\",\"Action\":\"s3:GetObject\",\"Resource\":\"arn:aws:s3:::$BUCKET/*\"},{\"Effect\":\"Allow\",\"Action\":[\"logs:CreateLogGroup\",\"logs:CreateLogStream\",\"logs:PutLogEvents\"],\"Resource\":\"arn:aws:logs:$REGION:$ACCOUNT:log-group:/aws/lambda-microvms/*\"}]}"
  sleep 12                                  # a new role isn't known everywhere at once
}

WORK=$(mktemp -d); trap 'rm -rf "$WORK"' EXIT
cp Dockerfile requirements.txt runner.py "$WORK"; cp ../../backend/primnox2/sandbox/doc_themes.py "$WORK/primnox_docs.py"
KEY=$NAME-$(date -u +%Y%m%d-%H%M%S).zip
(cd "$WORK" && python3 -m zipfile -c "$KEY" Dockerfile requirements.txt runner.py primnox_docs.py)
aws s3 cp --only-show-errors "$WORK/$KEY" "s3://$BUCKET/$KEY"

# "ALL" is for unshare in runner.py: without it the code it runs would have the internet. The code itself gets none of it.
set -- --code-artifact "uri=s3://$BUCKET/$KEY" --base-image-arn "arn:aws:lambda:$REGION:aws:microvm-image:al2023-1" --build-role-arn "$ROLE" \
  --additional-os-capabilities ALL --resources minimumMemoryInMiB=1024 --hooks 'port=8080,microvmImageHooks={ready=ENABLED,readyTimeoutInSeconds=120}'
if aws lambda-microvms get-microvm-image --image-identifier "$IMAGE" >/dev/null 2>&1; then
  aws lambda-microvms update-microvm-image --image-identifier "$IMAGE" "$@" --query imageVersion --output text
else
  aws lambda-microvms create-microvm-image --name "$NAME" "$@" --query imageVersion --output text
fi
