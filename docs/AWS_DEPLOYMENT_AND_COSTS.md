# FrostLink – AWS Deployment, IAM Permissions & Cost Guide

## 1. Deployment Architecture

- **Frontend:** AWS Amplify Hosting (`frostlink/frontend`) connected to Git repository, configured with `VITE_API_BASE_URL` pointing to the API Gateway endpoint and `VITE_DEMO_MODE=false`.
- **Backend & Scheduled Jobs:** AWS SAM (`frostlink/infrastructure/template.yaml`) deploys:
  - Amazon API Gateway (HTTP API) → AWS Lambda (`FrostLinkApiFunction` via Mangum + FastAPI)
  - EventBridge Cron (`rate(6 hours)`) → AWS Lambda (`ScheduledMonitorFunction`)
  - 10+ Amazon DynamoDB tables (`PAY_PER_REQUEST`, including TTL on `QRVerificationTokens`)
  - Private encrypted S3 buckets (`DeliveryEvidenceBucket`, `DonationImagesBucket`)
  - Amazon Cognito User Pool & App Client
  - Amazon SNS Alert Topic

---

## 2. Step-by-Step AWS Deployment

### Prerequisites
- AWS CLI configured (`aws configure`)
- AWS SAM CLI installed (`sam --version`)
- Node.js 20+ & Python 3.12+

### Deploy Backend with AWS SAM
```bash
cd frostlink/infrastructure
sam build --template-file template.yaml
sam deploy --guided \
  --stack-name frostlink-prod \
  --capabilities CAPABILITY_IAM \
  --parameter-overrides EnvironmentName=prod
```
Note the output values: `ApiEndpoint`, `UserPoolId`, `EvidenceBucket`, `AlertTopicArn`.

### Deploy Frontend with AWS Amplify
1. Open **AWS Amplify Console** → **Create new app** → Connect repository (`frostlink/frontend`).
2. Set build root to `frostlink/frontend`, build command `npm run build`, output directory `dist`.
3. Add environment variables in Amplify:
   - `VITE_API_BASE_URL=https://<api-id>.execute-api.<region>.amazonaws.com/api/v1`
   - `VITE_DEMO_MODE=false`
4. Trigger deploy.

---

## 3. Required IAM Permissions (Least-Privilege Summary)

| Service | Required Actions | Scope |
|---|---|---|
| **DynamoDB** | `GetItem`, `PutItem`, `UpdateItem`, `Query`, `Scan` | `arn:aws:dynamodb:<region>:<account>:table/frostlink-prod-*` |
| **S3** | `PutObject`, `GetObject` | `DeliveryEvidenceBucket/*`, `DonationImagesBucket/*` |
| **Cognito** | JWKS verification (public) + admin group lookup if needed | `UserPoolId` |
| **Rekognition** | `rekognition:DetectLabels` | `*` (stateless call) |
| **Bedrock** | `bedrock:InvokeModel`, `bedrock:Converse` | Selected Claude Haiku/Sonnet model ARN |
| **SNS** | `sns:Publish` | `FrostLinkAlertTopic` ARN |
| **CloudWatch** | `logs:CreateLogGroup`, `logs:CreateLogStream`, `logs:PutLogEvents` | Lambda log groups |

Never embed `AWS_ACCESS_KEY_ID` or `AWS_SECRET_ACCESS_KEY` in source code. Use Lambda execution roles in AWS and `.env` locally.

---

## 4. Estimated AWS Service Costs (Hackathon / Pilot Scale)

Assuming **1,000 active users**, **20,000 API requests/month**, **500 Rekognition scans/month**, and **500 Bedrock summaries/month**:

| Service | Free Tier / Billing Model | Estimated Monthly Cost (USD) |
|---|---|---|
| AWS Lambda + API Gateway | 1M requests free (Lambda), $1/M (HTTP API) | $0.00 – $1.50 |
| Amazon DynamoDB | On-demand (25 GB free tier) | $0.00 – $2.00 |
| Amazon S3 | 5 GB free tier + AES256 | $0.10 – $0.50 |
| Amazon Cognito | Free up to 10,000 MAUs | $0.00 |
| Amazon Rekognition | 5,000 images/mo free (first 12 mo) / $1 per 1k | $0.00 – $0.50 |
| Amazon Bedrock (Claude 3 Haiku) | Pay per 1k tokens (~$0.25/M input) | $0.50 – $2.00 |
| Amazon SNS + EventBridge | 1M publishes free / scheduled rules free | $0.00 |
| AWS Amplify Hosting | 1,000 build mins + 15 GB served free | $0.00 – $1.00 |
| **Total Estimated Pilot Cost** | | **~$1.00 – $7.50 / month** |
