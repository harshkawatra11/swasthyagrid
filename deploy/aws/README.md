# deploy/aws

Operator notes for the AWS build of SwasthyaGrid. One EC2 instance in ap-southeast-2 (Sydney) runs three Docker
containers: Nginx, the Next.js frontend and the FastAPI backend. CloudFront sits in front and gives the one public
HTTPS URL. Amazon Bedrock answers the LLM calls, S3 keeps state snapshots and release tarballs, SSM Parameter Store
holds the API keys and CloudWatch Logs collects container output.

## Files

| File | What it does |
|---|---|
| `userdata.sh` | EC2 user data for Amazon Linux 2023. Installs Docker, adds 4 GB of swap for the frontend build, creates `/opt/swasthyagrid`. |
| `deploy.sh` | Runs on the instance as root through SSM Run Command. Reads keys from SSM into a private env file, builds both images, and starts the three containers with the awslogs driver. Usage: `deploy.sh <cloudfront-domain> <s3-bucket>`. |
| `nginx.conf` | Sends `/be/` to the backend with the prefix stripped (WebSocket and SSE friendly, buffering off) and everything else to the frontend. `/nginx-health` answers `ok`. |
| `bedrock.base_url` | One line: the Bedrock OpenAI-compatible endpoint the probe confirmed. |
| `bedrock.model` | One line: the Bedrock model id. |
| `llm.stream_with_tools` | One line: `true` or `false`, whether streamed tool calls worked in the probe. |

The backend gets `/be` because the frontend has a page at `/register` and the backend has an API router at `/register`.

No SSH is open. The security group allows port 80 from the CloudFront origin-facing prefix list only. Keys never sit
in the repo or the tarball; `deploy.sh` reads them from `/swasthyagrid/*` parameters with the instance role.

## Redeploy

1. From the repo root, pack `backend`, `frontend` and `deploy` into a tarball without `node_modules`, `.next`, `.venv`
   or any `.env` file, and copy it to `s3://<bucket>/releases/`.
2. Send an `AWS-RunShellScript` command to the instance that unpacks the tarball into `/opt/swasthyagrid/src` and runs
   `bash /opt/swasthyagrid/src/deploy/aws/deploy.sh <cloudfront-domain> <bucket>`.
3. Poll `aws ssm get-command-invocation` until the status is no longer `InProgress`. The last lines should show three
   containers `Up`, then `ok`, then the backend health JSON.

## Logs

```
aws logs tail /swasthyagrid/app --follow --profile swasthyagrid --region ap-southeast-2
```

Streams are `backend`, `frontend` and `nginx`. Deploy command output goes to `/swasthyagrid/deploy`.
