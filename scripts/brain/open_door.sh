#!/usr/bin/env bash
# Opens (or updates, or takes away) the door to the training of Primnox's own brain, in the AWS account you are signed in to.
# Run it in AWS CloudShell. What it sets up is in door.yaml beside it; what the door can do is written there too.
#
#   bash open_door.sh <fingerprint of the pass>     open it
#   bash open_door.sh close                         take everything away again, the folder with the results included
set -euo pipefail
export AWS_PAGER=""

STACK=primnox-brain
HERE=${PRIMNOX_BRAIN_FILES:-}
WHAT=${1:-}
say() { printf '%s\n' "$*"; }
stop() { say ""; say "Stopped: $*"; exit 1; }

command -v aws >/dev/null || stop "this has to run in AWS CloudShell, where the aws command is."
aws sts get-caller-identity --region us-east-1 >/dev/null 2>&1 || stop "AWS doesn't know who you are. Open CloudShell from the AWS console and try again."

# Where to train: the first region where this account may train and has a graphics machine, the cheapest first. An account
# of the kind AWS makes since October 2026 has one region of its own, and still shows the machines of others.
allowed() { # region, quota code -> how many machines
  local n
  n=$(aws service-quotas get-service-quota --region "$1" --service-code sagemaker --quota-code "$2" --query Quota.Value --output text 2>/dev/null) ||
    n=$(aws service-quotas get-aws-default-service-quota --region "$1" --service-code sagemaker --quota-code "$2" --query Quota.Value --output text 2>/dev/null) || n=0
  [[ $n =~ ^[0-9]+(\.[0-9]+)?$ ]] && printf '%s' "${n%%.*}" || printf 0
}
stands_in() { # the region the door is in already, if there is one
  local r
  for r in "$@"; do
    if aws cloudformation describe-stacks --region "$r" --stack-name $STACK >/dev/null 2>&1; then printf '%s' "$r"; break; fi
  done
}
HOME_REGION=${AWS_REGION:-${AWS_DEFAULT_REGION:-us-east-1}}
REGIONS=(us-east-1 us-west-2 ap-south-1 eu-west-1 ap-northeast-1)
[[ " ${REGIONS[*]} " == *" $HOME_REGION "* ]] || REGIONS+=("$HOME_REGION")
REGION=$(stands_in "${REGIONS[@]}")
MACHINE=yes

if [[ $WHAT == close ]]; then
  [[ -n $REGION ]] || stop "there is no door in this account."
  FOLDER=$(aws cloudformation describe-stacks --region "$REGION" --stack-name $STACK --query "Stacks[0].Outputs[?OutputKey=='Folder'].OutputValue" --output text)
  say "This deletes the door and the folder $FOLDER with everything in it."
  read -r -p "Type yes to go on: " sure </dev/tty
  [[ $sure == yes ]] || stop "nothing was deleted."
  [[ -z $FOLDER || $FOLDER == None ]] || aws s3 rm "s3://$FOLDER" --recursive --region "$REGION" >/dev/null
  aws cloudformation delete-stack --region "$REGION" --stack-name $STACK
  aws cloudformation wait stack-delete-complete --region "$REGION" --stack-name $STACK
  say "Gone."
  exit 0
fi

[[ $WHAT =~ ^[0-9a-f]{64}$ ]] || stop "the fingerprint is missing. Copy the whole line again."

say "Looking at your account (this takes about a minute)..."
if [[ -z $REGION ]]; then
  FOUND=$(mktemp -d)
  for r in "${REGIONS[@]}"; do
    (aws sagemaker list-training-jobs --region "$r" --max-items 1 >/dev/null 2>&1 || exit 0
    touch "$FOUND/$r.may"
    for code in L-56AE9D73 L-A1025C0C L-B6D80D9C L-2D6DEB3C; do   # g6.xlarge, g6.2xlarge, g5.xlarge, g5.2xlarge
      if [[ $(allowed "$r" $code) -ge 1 ]]; then touch "$FOUND/$r"; break; fi
    done) &
  done
  wait
  for r in "${REGIONS[@]}"; do if [[ -f $FOUND/$r ]]; then REGION=$r; break; fi; done
  # No machine anywhere yet: Claude asks Amazon for one through the door. The region it is opened in comes first then.
  for r in "$HOME_REGION" "${REGIONS[@]}"; do if [[ -z $REGION && -f $FOUND/$r.may ]]; then REGION=$r; MACHINE=no; fi; done
  [[ -n $REGION ]] || stop "this account may not use SageMaker, Amazon's training service. Send Claude this line."
fi

# What may be spent: what is left of the credit, less ten dollars. A free account closes when it is all gone.
PLAN=$(aws freetier get-account-plan-state --region us-east-1 --query accountPlanType --output text 2>/dev/null || true)
LEFT=$(aws freetier get-account-plan-state --region us-east-1 --query accountPlanRemainingCredits.amount --output text 2>/dev/null || true)
if [[ $PLAN != FREE || ! $LEFT =~ ^[0-9]+(\.[0-9]+)?$ ]]; then
  say ""
  say "Your account isn't on the free plan, or AWS won't say. Beyond the credit, things would cost you real money."
  say "Billing > Credits in the AWS console shows how much credit is left."
  read -r -p "How many dollars of credit are left? " LEFT </dev/tty
  [[ $LEFT =~ ^[0-9]+(\.[0-9]+)?$ ]] || stop "that wasn't a number. Nothing was set up."
fi
LIMIT=$((${LEFT%%.*} - 10))
[[ $LIMIT -ge 1 ]] || stop "too little credit is left ($LEFT dollars). Nothing was set up."
# Opened again: the door goes on counting from its first day, so what it was allowed then still holds. (It also asks Amazon
# before each job what is left.)
BEFORE=$(aws cloudformation describe-stacks --region "$REGION" --stack-name $STACK --query "Stacks[0].Parameters[?ParameterKey=='LimitUsd'].ParameterValue" --output text 2>/dev/null || true)
[[ $BEFORE =~ ^[0-9]+$ && $BEFORE -gt $LIMIT ]] && LIMIT=$BEFORE

TEMPLATE=$(mktemp)
if [[ -n $HERE && -f $HERE/door.yaml ]]; then cp "$HERE/door.yaml" "$TEMPLATE"
elif [[ -n $HERE ]]; then curl -fsSL "$HERE/door.yaml" -o "$TEMPLATE" || stop "the template couldn't be fetched. Try again."
else cp "$(dirname "$0")/door.yaml" "$TEMPLATE" 2>/dev/null || stop "door.yaml is missing."; fi

say "Setting it up (about two minutes)..."
if ! aws cloudformation deploy --region "$REGION" --stack-name $STACK --template-file "$TEMPLATE" --capabilities CAPABILITY_IAM \
     --no-fail-on-empty-changeset --parameter-overrides "PassFingerprint=$WHAT" "LimitUsd=$LIMIT" >/tmp/primnox-door.log 2>&1; then
  say ""
  aws cloudformation describe-stack-events --region "$REGION" --stack-name $STACK --max-items 40 \
    --query "StackEvents[?contains(ResourceStatus, 'FAILED')].[LogicalResourceId,ResourceStatusReason]" --output text 2>/dev/null | head -8 || true
  tail -3 /tmp/primnox-door.log
  stop "AWS refused something. Send Claude the lines above."
fi
ADDRESS=$(aws cloudformation describe-stacks --region "$REGION" --stack-name $STACK --query "Stacks[0].Outputs[?OutputKey=='Address'].OutputValue" --output text)

[[ $ADDRESS == https://* ]] || stop "it was set up, but AWS didn't give the door an address. Run the same line once more."

say ""
say "Done. Send Claude this line:"
say ""
say "  $ADDRESS"
say ""
say "It isn't a secret. Spending stops by itself at \$$LIMIT."
[[ $MACHINE == yes ]] || say "Your account may not have a graphics machine yet. Claude can ask Amazon for one through the door."
say "To take everything away again: run the same line with the word close at its end instead of the long number."
