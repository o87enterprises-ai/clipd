<p align="center">
  <img src="dashboard/public/clipd-logo.png" alt="Clip'd" width="420">
</p>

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

Hosted plans (rolling windows): Free 1 video / month · Pro $2.99/mo, 2 / week · Premium $7.99/mo, 6 / week ·
Platinum $14.99/mo, 12 / week. Every paid plan starts with a 30-day free trial (one per account).
Regenerating a clip you already counted is free.

## Hosted setup: accounts, Stripe, search limits

Set these on the API host (never commit them):

```
CLIPD_MODE=hosted
SECRET_KEY=<24+ random characters; signs login tokens>
YOUTUBE_API_KEY=...            DATABASE_URL=postgresql://...      SECRET_KEY=...
APP_URL=https://<your dashboard>         # Stripe redirects back here
STRIPE_SECRET_KEY=sk_...  STRIPE_WEBHOOK_SECRET=whsec_...
STRIPE_PRICE_PRO=price_...  STRIPE_PRICE_PREMIUM=price_...  STRIPE_PRICE_PLATINUM=price_...
```

1. **Stripe:** with a test-mode `STRIPE_SECRET_KEY` in your shell, run `python -m scripts.stripe_setup`
   (add `--webhook-url https://<api>/billing/webhook` to create the endpoint too). It prints the `STRIPE_PRICE_*`
   lines. Without `--webhook-url`, add an endpoint in the Stripe dashboard for
   `customer.subscription.created|updated|deleted` and copy its signing secret into `STRIPE_WEBHOOK_SECRET`.
   Checkout starts the 30-day trial; the webhook moves the account between plans and back to Free on cancel.
2. **Admin and complimentary accounts:** `python -m scripts.create_user --email you@x.com --admin --plan platinum --comped`
   (prompts for the password). `--comped` plans are never changed by Stripe. Admins can also use `PUT /admin/users/{id}`.
3. **Search limits:** discover results are stored as JSON text in `search_cache` (24h), so repeats cost no quota.
   Fresh YouTube lookups are capped per plan per day and by a global daily unit budget (`YT_DAILY_UNIT_BUDGET`,
   default 9000 of YouTube's 10,000), plus a per-account burst limit. Over a limit the API returns 429 with `Retry-After`.

## AI keys (every install, bring your own)

The server has no inference key. Each account saves its own under Settings: one speech key (Groq, OpenAI or a custom
OpenAI-compatible endpoint) and one or more scoring keys, tried in order when one is rate-limited. Settings links the free signups.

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
copy .env.example .env          # CLIPD_EAGER=1 runs without Redis; add AI keys in Settings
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

Per-user data isolation (sources, clips and brand kits are still shared by all accounts), per-user YouTube OAuth
tokens for publishing, Alembic migrations (new columns need a manual migration on an existing database),
a job queue in production (Redis + worker), YouTube API compliance audit and quota extension.

## License

Clip'd's code is released under the [MIT License](LICENSE). The MIT license covers this software only, not the videos and music you clip: you still need the rights to anything you reuse (see the notes above).


## Reels

`/app/reels/` turns your own clips, pictures, voice recording or script into a captioned 9:16 reel.

- **AI editor (optional):** add a scoring key under Settings. It studies your example reel and footage, then plans the cuts, captions and overlays. Without it the edit uses a fixed cutting pace.
- **Needs:** FFmpeg. Captions need a speech key under Settings.
- **Animated titles:** need Node.js (HyperFrames runs through `npx`). Without it they are left out.
- **Narration from a script:** uses the free `edge-tts` package, an unofficial client for Microsoft's voices.
