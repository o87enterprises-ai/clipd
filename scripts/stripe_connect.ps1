# One-shot Stripe hookup: prompts (hidden) for your Stripe secret key, creates products/prices + webhook,
# stores the secrets in Google Secret Manager and updates the Cloud Run service. Nothing is printed or committed.
param([string]$Project = "clipd-api", [string]$Region = "us-central1", [string]$Service = "clipd-api")
$ErrorActionPreference = "Stop"
$env:Path += ";$env:LOCALAPPDATA\Google\Cloud SDK\google-cloud-sdk\bin"
$py = Join-Path $PSScriptRoot "..\.venv\Scripts\python.exe"

$sec = Read-Host "Stripe secret key (sk_test_... or sk_live_...)" -AsSecureString
$key = [Runtime.InteropServices.Marshal]::PtrToStringAuto([Runtime.InteropServices.Marshal]::SecureStringToBSTR($sec))
if ($key -notmatch '^(sk|rk)_(test|live)_') { throw "That doesn't look like a Stripe secret key." }
$env:STRIPE_SECRET_KEY = $key

$url = (gcloud run services describe $Service --project $Project --region $Region --format "value(status.url)")
$api = "https://$Service-7o6ukw2osa-uc.a.run.app"   # stable URL printed by the deploy
Push-Location (Join-Path $PSScriptRoot "..")
$out = & $py -m scripts.stripe_setup --webhook-url "$api/billing/webhook"
Pop-Location
$vars = @{}; $out | ForEach-Object { if ($_ -match '^(STRIPE_[A-Z_]+)=(.+)$') { $vars[$Matches[1]] = $Matches[2] } }
foreach ($k in "STRIPE_PRICE_PRO", "STRIPE_PRICE_PREMIUM", "STRIPE_PRICE_PLATINUM", "STRIPE_WEBHOOK_SECRET") { if (-not $vars[$k]) { throw "stripe_setup did not return $k" } }

function Save-Secret($name, $val) {
  $f = New-TemporaryFile; [IO.File]::WriteAllText($f, $val)
  $exists = gcloud secrets list --project $Project --filter="name~/$name$" --format="value(name)"
  if ($exists) { gcloud secrets versions add $name --project $Project --data-file $f | Out-Null }
  else { gcloud secrets create $name --project $Project --data-file $f | Out-Null }
  Remove-Item $f
}
Save-Secret "STRIPE_SECRET_KEY" $key
Save-Secret "STRIPE_WEBHOOK_SECRET" $vars["STRIPE_WEBHOOK_SECRET"]

gcloud run services update $Service --project $Project --region $Region `
  --update-secrets "STRIPE_SECRET_KEY=STRIPE_SECRET_KEY:latest,STRIPE_WEBHOOK_SECRET=STRIPE_WEBHOOK_SECRET:latest" `
  --update-env-vars "STRIPE_PRICE_PRO=$($vars['STRIPE_PRICE_PRO']),STRIPE_PRICE_PREMIUM=$($vars['STRIPE_PRICE_PREMIUM']),STRIPE_PRICE_PLATINUM=$($vars['STRIPE_PRICE_PLATINUM'])"
Write-Host "`nStripe connected. Webhook: $api/billing/webhook"
