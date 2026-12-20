# FrostLink – Complete Windows AWS Deployment Guide (`ap-south-1`)

This guide walks through deploying FrostLink to **Amazon Web Services** from **Windows PowerShell**, targeting:

- **Region:** `ap-south-1` (Mumbai)
- **SAM Stack:** `frostlink-production`
- **Database:** Amazon DynamoDB (15 tables, `PAY_PER_REQUEST`, zero RDS/SQLite)
- **Backend:** AWS Lambda + Amazon API Gateway (HTTP API) + EventBridge + SNS
- **Auth:** Amazon Cognito (User Pool + 5 role groups)
- **AI & Storage:** Amazon Bedrock, Amazon Rekognition, Private AES256 Amazon S3 buckets
- **Frontend:** AWS Amplify Hosting (`amplify.yml`)

> **Bedrock Region Note:** Verify in the **AWS Console → Amazon Bedrock → Model access (`ap-south-1`)** that `anthropic.claude-3-haiku-20240307-v1:0` (or another chosen Claude/Nova model) is enabled in Mumbai. If you prefer another model or inference profile, pass `BedrockModelId=...` in `--parameter-overrides`.

---

## 1. Install Required Tools on Windows

Run in **PowerShell**:

```powershell
# Install AWS CLI v2 and AWS SAM CLI
winget install -e --id Amazon.AWSCLI
winget install -e --id Amazon.SAM-CLI
```

Restart PowerShell, then verify:

```powershell
aws --version
sam --version
```

---

## 2. Configure AWS Credentials (or GitHub OIDC)

### Local CLI Deployment Credentials
```powershell
aws configure
# AWS Access Key ID: <your key>
# AWS Secret Access Key: <your secret>
# Default region name: ap-south-1
# Default output format: json

aws sts get-caller-identity
```

### GitHub Actions OIDC Setup (`.github/workflows/deploy-aws.yml`)
1. In **IAM → Identity Providers**, add OpenID Connect provider:
   - Provider URL: `https://token.actions.githubusercontent.com`
   - Audience: `sts.amazonaws.com`
2. Create an IAM Role trusting your GitHub repo (`repo:srimanreddy06/FrostLink:ref:refs/heads/main`) with permissions for CloudFormation, SAM deployment S3 bucket, IAM role creation for the stack, Lambda, API Gateway, DynamoDB, Cognito, S3, SNS, EventBridge, and CloudWatch Logs.
3. In your GitHub repository **Settings → Secrets and variables → Actions**:
   - Secret `AWS_GITHUB_OIDC_ROLE_ARN` = `arn:aws:iam::<ACCOUNT_ID>:role/<YourGitHubDeployRole>`
   - Secret `QR_TOKEN_SECRET` = a random 32+ character string
   - Variable `AMPLIFY_APP_URL` = `https://main.<amplify-app-id>.amplifyapp.com` (update after Amplify first deploy)

---

## 3. Deploy Backend Infrastructure with AWS SAM

From the `frostlink\infrastructure` directory:

```powershell
cd "c:\Users\srima\AWS PROJECT\frostlink\infrastructure"

# 1. Validate SAM template
sam validate --template-file template.yaml --region ap-south-1

# 2. Build Lambda deployment artifacts (uses backend/requirements.txt)
sam build --template-file template.yaml

# 3. Deploy stack to ap-south-1
$QrSecret = -join ((48..57) + (65..90) + (97..122) | Get-Random -Count 36 | ForEach-Object {[char]$_})

sam deploy `
  --stack-name frostlink-production `
  --region ap-south-1 `
  --capabilities CAPABILITY_IAM `
  --resolve-s3 `
  --no-confirm-changeset `
  --parameter-overrides `
    EnvironmentName=production `
    BedrockModelId=anthropic.claude-3-haiku-20240307-v1:0 `
    CorsAllowOrigin="*" `
    QrTokenSecret="$QrSecret"
```

After deployment succeeds, inspect the stack outputs:

```powershell
aws cloudformation describe-stacks `
  --stack-name frostlink-production `
  --region ap-south-1 `
  --query "Stacks[0].Outputs" `
  --output table
```

Record `ApiEndpoint`, `UserPoolId`, `UserPoolClientId`, `EvidenceBucket`, `DonationsBucket`, and `AlertTopicArn`.

Verify the live health endpoint:

```powershell
Invoke-RestMethod "<ApiEndpoint>/health"
# Expected: {"status":"healthy","service":"FrostLink API","demo_mode":false,"database_backend":"dynamodb","region":"ap-south-1"}
```

---

## 4. Deploy React + Vite Frontend on AWS Amplify

1. Push your approved repository changes to GitHub (`srimanreddy06/FrostLink`).
2. Open **AWS Console → AWS Amplify (`ap-south-1`) → Create new app → Host web app → GitHub**.
3. Select repository `srimanreddy06/FrostLink`, branch `main`. Amplify will automatically detect [amplify.yml](file:///c:/Users/srima/AWS%20PROJECT/frostlink/amplify.yml) (`appRoot: frontend`).
4. Under **Environment variables**, add:
   - `VITE_API_BASE_URL` = `<ApiEndpoint>/api/v1`
   - `VITE_DEMO_MODE` = `false`
5. Save and deploy.
6. Copy the generated Amplify URL (e.g. `https://main.d123456.amplifyapp.com`) and tighten CORS on the SAM stack:

```powershell
sam deploy `
  --stack-name frostlink-production `
  --region ap-south-1 `
  --capabilities CAPABILITY_IAM `
  --resolve-s3 `
  --parameter-overrides `
    EnvironmentName=production `
    CorsAllowOrigin="https://main.d123456.amplifyapp.com" `
    QrTokenSecret="$QrSecret"
```

---

## 5. Promote First Administrator in Cognito + DynamoDB

Because self-registration blocks `admin` role creation (`403 Forbidden`), create your first production admin via Cognito CLI:

```powershell
aws cognito-idp sign-up `
  --region ap-south-1 `
  --client-id "<UserPoolClientId>" `
  --username "admin@yourdomain.org" `
  --password "StrongAdminPassword123!" `
  --user-attributes Name=email,Value="admin@yourdomain.org" Name=name,Value="FrostLink Admin"

aws cognito-idp admin-confirm-sign-up `
  --region ap-south-1 `
  --user-pool-id "<UserPoolId>" `
  --username "admin@yourdomain.org"

aws cognito-idp admin-add-user-to-group `
  --region ap-south-1 `
  --user-pool-id "<UserPoolId>" `
  --username "admin@yourdomain.org" `
  --group-name "admin"
```

Then insert the matching profile item in `frostlink-production-Users` using the Cognito `UserSub` as `user_id` and `role="admin"`.
