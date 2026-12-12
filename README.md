# Clip'd

Search a topic, pick source videos, let Clip'd find the most replayed / most viral segments, then generate
branded vertical Shorts with captions and background music, review them, and post to your YouTube channel.

Flow: **Discover** (topics/keywords → channels + videos, in-app embed viewer) → **My videos** (pick, analyze)
→ **Segments** (approve/trim, choose music) → **Review & post** (credits, copyright check, upload).

## Two modes (`CLIPD_MODE`)

| | `selfhost` (default, open source) | `hosted` |
|---|---|---|
| YouTube keys | **You supply your own** (Settings tab) | The service's keys (server env) |
| Limits | None | Plan quotas (below) |

Hosted plans (rolling windows): Free trial 1 video / month · Pro 1 / week · Premium 7 / week · Platinum 1 / day.
Regenerating a clip you already counted is free. Billing is **not wired up yet** (see TODO).

## Your own YouTube keys (self-host)

1. Create a project in Google Cloud Console and enable **YouTube Data API v3**.
2. **API key** (search, channel branding): Credentials → Create credentials → API key. Paste it in Settings, or put
   `YOUTUBE_API_KEY=` in `.env`.
3. **OAuth client** (publishing): Credentials → OAuth client ID → Desktop app. Save the JSON as
   `secrets/youtube_client.json`, then run `python -m scripts.youtube_auth`.
4. Quota: the default is 10,000 units/day. A search costs 100 and an upload 1,600, so roughly 6 uploads/day.
   Videos uploaded through an **unverified** API project are locked to private until Google audits it.

## Run

```powershell
uv venv; uv pip install -r requirements.txt
copy .env.example .env          # set OPENAI_API_KEY; CLIPD_EAGER=1 runs without Redis
uvicorn app.main:app --port 8000
cd dashboard; npm install; npm run dev
```
Demo without any keys: set `DATABASE_URL=sqlite:///./demo.db`, `CLIPD_DRY_RUN=1`, `CLIPD_EAGER=1`, then
`python -m scripts.seed_demo` (needs `ffmpeg` on PATH). Uploads are skipped in dry-run mode.
Tests: `python -m pytest tests -q`.

## Dashboard on Cloudflare Pages

`dashboard/` is a static export. `NEXT_PUBLIC_API_URL=https://your-api npm run build`, then
`npx wrangler pages deploy out --project-name clipd`. Pages only hosts the UI: the API needs FFmpeg, Postgres and
a worker, so it runs on a separate host (VM, Fly.io, Railway, ...).

## Licensing and copyright (read this)

- Attribution is **not** a license. Crediting a creator in the description does not give you the right to
  reupload their video, and it does not stop Content ID claims.
- Use the **Creative Commons only** filters for sources and music when you can. Standard-license music is flagged,
  and you must acknowledge the risk before posting.
- Brand kits: colors come from the source channel's avatar; fonts cannot be read from YouTube. A logo overlay is
  only added if you upload one or opt in. Don't present a clip as the original channel's official content.
- Downloading videos with yt-dlp and the "most replayed" data are outside the official YouTube API and may
  conflict with YouTube's Terms of Service. You are responsible for compliance.

## TODO before a hosted launch

User auth and per-user OAuth tokens, Stripe billing + webhooks driving `accounts.plan`, Alembic migrations,
a job queue in production (Redis + worker), YouTube API compliance audit and quota extension.
