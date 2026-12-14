<#
Deploy the Clip'd API to Google Cloud Run inside the free tier, with hard cost limits.
Run from the repo root after `gcloud auth login`. Secrets are prompted for (never typed on the command line)
and stored in Secret Manager. Re-run any time to redeploy.

  .\scripts\deploy_cloudrun.ps1 -Project clipd-api-123456
#>
param(
  [Parameter(Mandatory)] [string] $Project,
  [string] $Region = "us-central1",          # free-tier regions: us-central1, us-east1, us-west1
  [string] $Service = "clipd-api",
  [string] $LlmBaseUrl = "https://api.groq.com/openai/v1",   # free tier, no card; "" = OpenAI
  [string] $WhisperModel = "whisper-large-v3-turbo", [string] $LlmModel = "openai/gpt-oss-120b",
  [switch] $SkipSecrets,                      # re-run without the secret prompts
  [string] $AppUrl = "https://clipd-8lo.pages.dev",
  [string] $PricePro = "", [string] $PricePremium = "", [string] $PricePlatinum = ""   # from scripts/stripe_setup.py
)
$ErrorActionPreference = "Stop"
if ($Region -notin "us-central1","us-east1","us-west1") { throw "$Region is not a free-tier region." }
gcloud config set project $Project | Out-Null

gcloud services enable run.googleapis.com cloudbuild.googleapis.com artifactregistry.googleapis.com `
  secretmanager.googleapis.com cloudscheduler.googleapis.com

function Set-Secret($name, $prompt, [switch]$generate) {
  $exists = gcloud secrets list --filter="name~/$name$" --format="value(name)"
  if ($exists -and -not $generate) { $a = Read-Host "$name already stored. Replace it? (y/N)"; if ($a -ne "y") { return } }
  elseif ($exists -and $generate) { return }
  if ($generate) { $val = -join ((48..57 + 97..122) | Get-Random -Count 48 | % { [char]$_ }) }
  else { $sec = Read-Host $prompt -AsSecureString; $val = [Runtime.InteropServices.Marshal]::PtrToStringAuto([Runtime.InteropServices.Marshal]::SecureStringToBSTR($sec)) }
  if (-not $val) { return }
  $tmp = New-TemporaryFile; Set-Content $tmp $val -NoNewline
  if ($exists) { gcloud secrets versions add $name --data-file=$tmp | Out-Null }
  else { gcloud secrets create $name --data-file=$tmp | Out-Null }
  Remove-Item $tmp
}
if (-not $SkipSecrets) {
Set-Secret SECRET_KEY "" -generate
Set-Secret CRON_SECRET "" -generate
Set-Secret DATABASE_URL "Supabase Postgres connection string (pooler URI)"
Set-Secret YOUTUBE_API_KEY "YouTube Data API key"
Set-Secret OPENAI_API_KEY "Groq API key (free, console.groq.com/keys) or OpenAI key"
Set-Secret STRIPE_SECRET_KEY "Stripe secret key (sk_test_... first; blank to skip)"
Set-Secret STRIPE_WEBHOOK_SECRET "Stripe webhook signing secret (whsec_...; blank to skip)"
}

# Cloud Run runs as the default compute service account; let it read the secrets.
$num = gcloud projects describe $Project --format "value(projectNumber)"
gcloud projects add-iam-policy-binding $Project --member "serviceAccount:$num-compute@developer.gserviceaccount.com" `
  --role roles/secretmanager.secretAccessor --condition=None | Out-Null

$secrets = "SECRET_KEY=SECRET_KEY:latest,CRON_SECRET=CRON_SECRET:latest,DATABASE_URL=DATABASE_URL:latest," +
  "YOUTUBE_API_KEY=YOUTUBE_API_KEY:latest,OPENAI_API_KEY=OPENAI_API_KEY:latest"
foreach ($s in "STRIPE_SECRET_KEY","STRIPE_WEBHOOK_SECRET","YTDLP_COOKIES") {
  if (gcloud secrets list --filter="name~/$s$" --format="value(name)") { $secrets += ",$s=${s}:latest" }
}

# The cost guardrails: one instance, request-based billing (CPU only while a request runs), scale to zero,
# 2 vCPU / 2 GiB (what the free tier is measured in). Do not raise --max-instances.
gcloud run deploy $Service --source . --region $Region --allow-unauthenticated `
  --max-instances 1 --min-instances 0 --concurrency 8 --cpu 2 --memory 2Gi --timeout 900 `
  --cpu-throttling --no-cpu-boost `
  --set-env-vars "APP_URL=$AppUrl,STRIPE_PRICE_PRO=$PricePro,STRIPE_PRICE_PREMIUM=$PricePremium,STRIPE_PRICE_PLATINUM=$PricePlatinum,LLM_BASE_URL=$LlmBaseUrl,WHISPER_MODEL=$WhisperModel,LLM_MODEL=$LlmModel" `
  --set-secrets $secrets

$url = gcloud run services describe $Service --region $Region --format "value(status.url)"

# Cloud Scheduler (3 jobs free) pokes /internal/tick every minute; that request is what runs queued work.
$cron = gcloud secrets versions access latest --secret CRON_SECRET
$have = gcloud scheduler jobs list --location $Region --filter="name~/clipd-tick$" --format="value(name)"
$verb = if ($have) { "update" } else { "create" }
$hdr = if ($have) { "--update-headers" } else { "--headers" }
gcloud scheduler jobs $verb http clipd-tick --location $Region --schedule "* * * * *" --uri "$url/internal/tick" `
  --http-method POST $hdr "x-cron-secret=$cron" --attempt-deadline 15m

Write-Host "`nAPI: $url"
Write-Host "Stripe webhook URL: $url/billing/webhook"
Write-Host "Next: set NEXT_PUBLIC_API_URL=$url and redeploy the dashboard."
