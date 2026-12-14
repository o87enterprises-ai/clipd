# Store YouTube cookies for yt-dlp (fixes "Sign in to confirm you're not a bot" on Cloud Run).
#
#   .\scripts\set_ytdlp_cookies.ps1 -File C:\path\to\cookies.txt
#
# Use a THROWAWAY Google account, never your main/channel account (it can get flagged or locked).
# Export in Netscape format from a private window with a cookies.txt browser extension, then close
# that window right away (an open session rotates the cookies). Nothing is printed; delete the file after.
# Cookies expire every few weeks: just run this again with a fresh export.
param(
  [Parameter(Mandatory = $true)][string]$File,
  [string]$Project = "clipd-api", [string]$Region = "us-central1", [string]$Service = "clipd-api"
)
$ErrorActionPreference = "Stop"
$env:Path += ";$env:LOCALAPPDATA\Google\Cloud SDK\google-cloud-sdk\bin"

if (-not (Test-Path $File)) { throw "File not found: $File" }
$text = Get-Content $File -Raw
if ($text -notmatch "youtube\.com|google\.com") { throw "That doesn't look like a YouTube cookies.txt (no youtube.com/google.com entries)." }
if ($text.Length -gt 60000) { throw "File is too large for a secret (60 KB max). Export only youtube.com cookies." }

$exists = gcloud secrets list --project $Project --filter="name~/YTDLP_COOKIES$" --format="value(name)"
if ($exists) { gcloud secrets versions add YTDLP_COOKIES --project $Project --data-file $File | Out-Null }
else { gcloud secrets create YTDLP_COOKIES --project $Project --data-file $File | Out-Null }

# Mount it as the YTDLP_COOKIES env var and roll a new revision so the running instance picks it up.
gcloud run services update $Service --project $Project --region $Region `
  --update-secrets "YTDLP_COOKIES=YTDLP_COOKIES:latest" `
  --update-env-vars "COOKIES_UPDATED=$(Get-Date -Format yyyyMMddHHmm)"
Write-Host "`nCookies stored and deployed. Delete $File now."
