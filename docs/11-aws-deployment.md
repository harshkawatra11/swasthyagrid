# 11. Deploying SwasthyaGrid on AWS

This is the deployment behind the live prototype for Techfest 2026-27 Campus to Cloud. It puts the whole app
behind one HTTPS URL: Amazon CloudFront in front of one Amazon EC2 instance that runs Nginx, the Next.js frontend
and the FastAPI backend in Docker. Amazon Bedrock answers questions, Amazon S3 keeps the state snapshot, SSM
Parameter Store holds the speech keys and CloudWatch Logs collects the logs. All data in the app is simulated.

## Overview

| AWS service | What it does in SwasthyaGrid | Why this one |
|---|---|---|
| Amazon CloudFront | One HTTPS URL for the app, the REST API, the live stream and the voice WebSocket | TLS and WebSockets with no certificate to manage; edges in India |
| Amazon EC2 (t8i.small, Amazon Linux 2023) | Runs Nginx, the Next.js frontend and the FastAPI backend in Docker | The backend holds a live simulation loop, a server-sent event stream and voice sockets, which need a long-running process |
| Amazon Bedrock (openai.gpt-oss-120b) | Answers typed and spoken questions and drafts register lines, calling tools that read live data | Managed model in the same region; short-term API keys minted from the instance role, so no model secret sits on the server |
| Amazon S3 | Keeps a snapshot of the supply-chain state and the release bundles | A rebuilt instance resumes where it left off; versioned and encrypted |
| AWS Systems Manager | Parameter Store holds speech keys as SecureString; Run Command deploys each release | No SSH port open; no keys in the image or the repository |
| Amazon CloudWatch Logs | Collects backend, frontend and Nginx logs | One place to read errors during the demo |
| AWS IAM | One instance role with only the permissions above | Least privilege |
| AWS Budgets | Alert at 80% of a $10 monthly budget | Keeps the build inside Free plan credits |

Gnani Vachana speech (Sarvam as fallback) stays outside AWS. Its Hindi and Hinglish models are the reason the
register works by voice.

### Region

The prototype runs in Sydney (`ap-southeast-2`) because the hackathon's AWS project only allows that region. A
state deployment would run in Mumbai (`ap-south-1`). The move is one variable: set `REGION` in the commands below
and in `deploy/aws/deploy.sh`, and point `BEDROCK_BASE_URL` at the Mumbai endpoint. The Sydney prototype does not
store data in India: it is held in Sydney.

## Prerequisites

- AWS CLI v2, signed in with `aws login` (or any profile that can create the resources below).
- Python 3.12 with `httpx` and `aws-bedrock-token-generator` for the Bedrock probe.
- Bedrock model access for gpt-oss in your region (open the Bedrock console once if the probe returns 403).
- No Docker on your laptop is needed. Images are built on the instance.

In Git Bash on Windows, set `MSYS_NO_PATHCONV=1` before the commands below. Without it, Git Bash rewrites
arguments such as `/aws/service/...` into Windows paths and the AMI lookup fails with `ParameterNotFound`.

```bash
export AWS_PROFILE=<profile> REGION=ap-southeast-2 AWS_REGION=ap-southeast-2
export ACCT=$(aws sts get-caller-identity --query Account --output text)
export BUCKET=<app>-state-$ACCT
```

## Step by step

### 1. Probe Bedrock

Run a Chat Completions call, a tool call and a streamed tool call against the OpenAI-compatible endpoints
(`https://bedrock-mantle.<region>.api.aws/v1` with `openai.gpt-oss-120b`, and
`https://bedrock-runtime.<region>.amazonaws.com/openai/v1` with `openai.gpt-oss-120b-1:0`). Write the endpoint,
model and whether streaming carries tool calls into `deploy/aws/bedrock.base_url`, `deploy/aws/bedrock.model` and
`deploy/aws/llm.stream_with_tools`. `deploy.sh` reads those three files. In Sydney on 28 Nov 2026 all four
combinations passed; the mantle endpoint was chosen because it returns clean content, while the runtime endpoint
puts `<reasoning>` tags inline (the client strips them either way).

### 2. S3 bucket

```bash
aws s3api create-bucket --bucket $BUCKET --create-bucket-configuration LocationConstraint=$REGION
aws s3api put-public-access-block --bucket $BUCKET --public-access-block-configuration BlockPublicAcls=true,IgnorePublicAcls=true,BlockPublicPolicy=true,RestrictPublicBuckets=true
aws s3api put-bucket-encryption --bucket $BUCKET --server-side-encryption-configuration '{"Rules":[{"ApplyServerSideEncryptionByDefault":{"SSEAlgorithm":"AES256"}}]}'
aws s3api put-bucket-versioning --bucket $BUCKET --versioning-configuration Status=Enabled
aws s3api put-bucket-lifecycle-configuration --bucket $BUCKET --lifecycle-configuration '{"Rules":[{"ID":"old-versions","Status":"Enabled","Filter":{},"NoncurrentVersionExpiration":{"NoncurrentDays":14}}]}'
```

### 3. Keys into Parameter Store

Store each speech key as a SecureString under `/swasthyagrid/`. Pass the value from a file, never on the command
line:

```bash
aws ssm put-parameter --name /swasthyagrid/GNANI_API_KEY --type SecureString --overwrite --value file://<file holding the key>
# repeat for SARVAM_API_KEY, GEMINI_API_KEY, LOGISTICS_SERVICE_TOKEN; delete the files afterwards
```

### 4. IAM role and instance profile

`policy.json` grants Bedrock calls with a bearer token, read and write on the state bucket, read on
`/swasthyagrid/*` parameters, KMS decrypt through SSM only, and CloudWatch Logs writes:

```json
{"Version":"2012-10-17","Statement":[
 {"Sid":"Bedrock","Effect":"Allow","Action":["bedrock:CallWithBearerToken","bedrock:InvokeModel","bedrock:InvokeModelWithResponseStream","bedrock-mantle:CallWithBearerToken","bedrock-mantle:CreateInference"],"Resource":"*"},
 {"Sid":"State","Effect":"Allow","Action":["s3:GetObject","s3:PutObject","s3:DeleteObject","s3:ListBucket"],"Resource":["arn:aws:s3:::<bucket>","arn:aws:s3:::<bucket>/*"]},
 {"Sid":"Params","Effect":"Allow","Action":["ssm:GetParameter","ssm:GetParameters"],"Resource":"arn:aws:ssm:<region>:<account>:parameter/swasthyagrid/*"},
 {"Sid":"Decrypt","Effect":"Allow","Action":["kms:Decrypt"],"Resource":"*","Condition":{"StringEquals":{"kms:ViaService":"ssm.<region>.amazonaws.com"}}},
 {"Sid":"Logs","Effect":"Allow","Action":["logs:CreateLogGroup","logs:CreateLogStream","logs:PutLogEvents","logs:DescribeLogStreams"],"Resource":"*"}]}
```

```bash
aws iam create-role --role-name swasthyagrid-ec2 --assume-role-policy-document file://trust.json   # trust: ec2.amazonaws.com
aws iam put-role-policy --role-name swasthyagrid-ec2 --policy-name swasthyagrid-runtime --policy-document file://policy.json
aws iam attach-role-policy --role-name swasthyagrid-ec2 --policy-arn arn:aws:iam::aws:policy/AmazonSSMManagedInstanceCore
aws iam attach-role-policy --role-name swasthyagrid-ec2 --policy-arn arn:aws:iam::aws:policy/AmazonBedrockLimitedAccess
aws iam create-instance-profile --instance-profile-name swasthyagrid-ec2
aws iam add-role-to-instance-profile --instance-profile-name swasthyagrid-ec2 --role-name swasthyagrid-ec2
```

### 5. Security group: HTTP from CloudFront only, no SSH

```bash
VPC=$(aws ec2 describe-vpcs --filters Name=isDefault,Values=true --query 'Vpcs[0].VpcId' --output text)
SG=$(aws ec2 create-security-group --group-name swasthyagrid-web --description "SwasthyaGrid HTTP from CloudFront only" --vpc-id $VPC --query GroupId --output text)
PL=$(aws ec2 describe-managed-prefix-lists --filters Name=prefix-list-name,Values=com.amazonaws.global.cloudfront.origin-facing --query 'PrefixLists[0].PrefixListId' --output text)
aws ec2 authorize-security-group-ingress --group-id $SG --ip-permissions "IpProtocol=tcp,FromPort=80,ToPort=80,PrefixListIds=[{PrefixListId=$PL,Description=CloudFront}]"
```

### 6. EC2 instance and Elastic IP

`deploy/aws/userdata.sh` installs Docker and adds 4 GB of swap for the frontend build. IMDSv2 with hop limit 2
lets the containers use the instance role.

```bash
AMI=$(aws ssm get-parameter --name /aws/service/ami-amazon-linux-latest/al2023-ami-kernel-default-x86_64 --query Parameter.Value --output text)
IID=$(aws ec2 run-instances --image-id $AMI --instance-type t8i.small \
  --iam-instance-profile Name=swasthyagrid-ec2 --security-group-ids $SG \
  --metadata-options HttpTokens=required,HttpPutResponseHopLimit=2,HttpEndpoint=enabled \
  --block-device-mappings '[{"DeviceName":"/dev/xvda","Ebs":{"VolumeSize":20,"VolumeType":"gp3","DeleteOnTermination":true}}]' \
  --user-data file://deploy/aws/userdata.sh \
  --tag-specifications 'ResourceType=instance,Tags=[{Key=Name,Value=swasthyagrid}]' \
  --query 'Instances[0].InstanceId' --output text)
aws ec2 wait instance-running --instance-ids $IID
EIPA=$(aws ec2 allocate-address --domain vpc --query AllocationId --output text)
aws ec2 associate-address --instance-id $IID --allocation-id $EIPA
EIP=$(aws ec2 describe-addresses --allocation-ids $EIPA --query 'Addresses[0].PublicIp' --output text)
ORIGIN="ec2-$(echo $EIP | tr . -).$REGION.compute.amazonaws.com"
```

On an AWS Free plan account, pick an instance type the plan allows in your region (in Sydney: t8i.small or
t8i.micro). Wait until `aws ssm describe-instance-information` shows the instance `Online`.

### 7. CloudFront distribution

One origin (`$ORIGIN`, HTTP only, port 80), viewer protocol `redirect-to-https`, all seven HTTP methods. The
default behaviour uses the managed CachingDisabled policy (`4135ea2d-6df8-44a3-9df3-4b5a84be39ad`) with the
AllViewer origin request policy (`216adef6-5c7f-47e4-b989-5492eafa07d3`), so the API, SSE and WebSocket requests
pass through untouched. A second behaviour for `/_next/static/*` uses CachingOptimized
(`658327ea-f89d-4fab-a63d-7e88639e58f6`).

```bash
aws cloudfront create-distribution --distribution-config file://cf.json
```

Deployment takes 5 to 15 minutes. Check with `aws cloudfront get-distribution --id <id> --query Distribution.Status`.

### 8. Budget alert

```bash
aws budgets create-budget --account-id $ACCT --budget file://budget.json --notifications-with-subscribers file://notify.json --region us-east-1
```

`budget.json` sets $10 a month; `notify.json` emails the account owner at 80% of actual spend.

### 9. Ship a release

```bash
REL=$(git rev-parse --short HEAD)-$(date +%H%M)
git ls-files -co --exclude-standard backend frontend deploy > filelist.txt   # gitignored files, including .env, stay out
tar -czf rel-$REL.tgz -T filelist.txt
aws s3 cp rel-$REL.tgz s3://$BUCKET/releases/rel-$REL.tgz
aws ssm send-command --instance-ids $IID --document-name AWS-RunShellScript --timeout-seconds 3600 \
  --parameters file://cmd.json \
  --cloud-watch-output-config CloudWatchOutputEnabled=true,CloudWatchLogGroupName=/swasthyagrid/deploy
```

`cmd.json` downloads the tarball to `/opt/swasthyagrid/src` and runs
`bash deploy/aws/deploy.sh <cloudfront-domain> <bucket>`. The script reads the keys from Parameter Store into a
root-only env file, builds both images, and starts three containers on one Docker network: `sg-backend`,
`sg-frontend` and `sg-nginx`. The first frontend build on a t8i.small takes several minutes.

## Configuration reference

| Variable | Default | Purpose |
|---|---|---|
| `AWS_REGION` | `ap-southeast-2` | Region for Bedrock, S3 and SSM; `ap-south-1` for a Mumbai deployment |
| `BEDROCK_ENABLED` | `false` | Adds Amazon Bedrock to the LLM router |
| `BEDROCK_BASE_URL` | `https://bedrock-mantle.ap-southeast-2.api.aws/v1` | OpenAI-compatible Chat Completions endpoint |
| `BEDROCK_MODEL` | `openai.gpt-oss-120b` | Bedrock model id |
| `BEDROCK_API_KEY` | none | Long-term key; empty means short-term keys minted from the AWS role |
| `BEDROCK_REASONING_EFFORT` | `low` | Reasoning effort sent to the model |
| `STATE_S3_BUCKET` | none | Bucket that mirrors the logistics state file; unset turns the mirror off |
| `STATE_S3_PREFIX` | `logistics/` | Key prefix inside the bucket |
| `STATE_S3_MIN_INTERVAL_S` | `30` | Fewest seconds between two uploads of the state file |

`deploy.sh` also sets `LLM_PRIMARY=bedrock`, `ENVIRONMENT=production` and `FRONTEND_ORIGINS` to the CloudFront
URL. With none of these variables set, the app runs locally exactly as before, with Bedrock off.

## Operations

- Redeploy: step 9 with a new tarball.
- Logs: `aws logs tail /swasthyagrid/app --follow` (streams `backend`, `frontend`, `nginx`); deploy output is in
  `/swasthyagrid/deploy`.
- Origin health, checked from the instance: `aws ssm send-command` with `curl -fsS http://127.0.0.1/nginx-health` and
  `curl -fsS http://127.0.0.1/be/health`. The security group blocks direct access from a laptop by design.
- Demo reset: `POST /be/api/v1/logistics/admin/reset`. With `ENVIRONMENT=production` the admin endpoints
  return 403, so a reset means restarting the backend container after removing `/opt/swasthyagrid/data/logistics_state.json`
  and the S3 snapshot, or running the backend with a non-production environment for the reset.
- Cost: on-demand list prices for Sydney, read from the AWS Pricing API on 28 Nov 2026: t8i.small $0.03168 an
  hour, gp3 $0.096 per GB-month (20 GB), public IPv4 $0.005 an hour. That is about $23.1 for the instance, $1.92
  for the disk and $3.65 for the address over a 730-hour month, before Free plan credits. Bedrock gpt-oss-120b in
  Sydney lists at $0.1545 per million input tokens and $0.618 per million output tokens; 20 turns a day of
  3,000 input and 600 output tokens comes to about $0.50 a month. CloudFront, S3, SSM and CloudWatch Logs stay
  within their free allowances at demo traffic.

## Teardown

```bash
aws cloudfront get-distribution-config --id <id>          # note the ETag, set Enabled to false, update, wait, then:
aws cloudfront delete-distribution --id <id> --if-match <etag>
aws ec2 terminate-instances --instance-ids <instance-id>
aws ec2 release-address --allocation-id <eip-allocation-id>
aws ec2 delete-security-group --group-id <sg-id>          # after the instance is terminated
aws s3 rm s3://<bucket> --recursive && aws s3api delete-bucket --bucket <bucket>   # versioned: delete object versions too
aws iam remove-role-from-instance-profile --instance-profile-name swasthyagrid-ec2 --role-name swasthyagrid-ec2
aws iam delete-instance-profile --instance-profile-name swasthyagrid-ec2
aws iam delete-role-policy --role-name swasthyagrid-ec2 --policy-name swasthyagrid-runtime
aws iam detach-role-policy --role-name swasthyagrid-ec2 --policy-arn arn:aws:iam::aws:policy/AmazonSSMManagedInstanceCore
aws iam detach-role-policy --role-name swasthyagrid-ec2 --policy-arn arn:aws:iam::aws:policy/AmazonBedrockLimitedAccess
aws iam delete-role --role-name swasthyagrid-ec2
aws ssm delete-parameters --names /swasthyagrid/GNANI_API_KEY /swasthyagrid/SARVAM_API_KEY /swasthyagrid/GEMINI_API_KEY /swasthyagrid/LOGISTICS_SERVICE_TOKEN
aws budgets delete-budget --account-id <account> --budget-name swasthyagrid-monthly --region us-east-1
```
