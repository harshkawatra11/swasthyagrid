#!/usr/bin/env bash
# Builds and (re)starts SwasthyaGrid on one EC2 instance. Usage: deploy.sh <cloudfront-domain> <s3-bucket>
set -euo pipefail
CF="$1"; BUCKET="$2"; REGION=ap-southeast-2; ROOT=/opt/swasthyagrid; SRC=$ROOT/src
mkdir -p $ROOT/data && chown 1001:1001 $ROOT/data
# secrets from SSM Parameter Store, never echoed
param() { aws ssm get-parameter --region $REGION --with-decryption --name "/swasthyagrid/$1" --query Parameter.Value --output text 2>/dev/null || true; }
umask 077
cat > $ROOT/backend.env <<EOF
ENVIRONMENT=production
DATA_SOURCE=seed
LOGISTICS_STATE_PATH=/data/logistics_state.json
LOGISTICS_TIME_SCALE=60
LOGISTICS_ADMIN_ENABLED=true
FRONTEND_ORIGINS=["https://$CF"]
AWS_REGION=$REGION
AWS_DEFAULT_REGION=$REGION
BEDROCK_ENABLED=true
LLM_PRIMARY=bedrock
BEDROCK_BASE_URL=$(cat $SRC/deploy/aws/bedrock.base_url)
BEDROCK_MODEL=$(cat $SRC/deploy/aws/bedrock.model)
LLM_STREAM_WITH_TOOLS=$(cat $SRC/deploy/aws/llm.stream_with_tools)
STATE_S3_BUCKET=$BUCKET
GNANI_API_KEY=$(param GNANI_API_KEY)
SARVAM_API_KEY=$(param SARVAM_API_KEY)
GEMINI_API_KEY=$(param GEMINI_API_KEY)
LOGISTICS_SERVICE_TOKEN=$(param LOGISTICS_SERVICE_TOKEN)
EOF
umask 022
cd $SRC
docker build -t sg-backend:latest ./backend
docker build -t sg-frontend:latest \
  --build-arg NEXT_PUBLIC_API_BASE="https://$CF/be" \
  --build-arg NEXT_PUBLIC_VOICE_WS_URL="wss://$CF/be/ws/voice" ./frontend
docker network inspect sg >/dev/null 2>&1 || docker network create sg
for c in sg-nginx sg-frontend sg-backend; do docker rm -f $c >/dev/null 2>&1 || true; done
LOG="--log-driver=awslogs --log-opt awslogs-region=$REGION --log-opt awslogs-group=/swasthyagrid/app --log-opt awslogs-create-group=true"
docker run -d --name sg-backend --network sg --restart always $LOG --log-opt awslogs-stream=backend \
  --env-file $ROOT/backend.env -v $ROOT/data:/data sg-backend:latest \
  uvicorn app.main:app --host 0.0.0.0 --port 8000 --proxy-headers --forwarded-allow-ips='*'
docker run -d --name sg-frontend --network sg --restart always $LOG --log-opt awslogs-stream=frontend \
  -e API_BASE=http://sg-backend:8000 -e NEXT_PUBLIC_API_BASE="https://$CF/be" \
  -e NEXT_PUBLIC_VOICE_WS_URL="wss://$CF/be/ws/voice" sg-frontend:latest
docker run -d --name sg-nginx --network sg --restart always $LOG --log-opt awslogs-stream=nginx \
  -p 80:80 -v $SRC/deploy/aws/nginx.conf:/etc/nginx/conf.d/default.conf:ro nginx:1.27-alpine
sleep 8
docker ps --format '{{.Names}} {{.Status}}'
curl -fsS http://127.0.0.1/nginx-health && curl -fsS http://127.0.0.1/be/health
