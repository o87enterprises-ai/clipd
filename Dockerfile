# --- build the PO-token generator (bgutil) that helps yt-dlp past YouTube's bot check on datacenter IPs.
# Non-fatal: if the build fails the image still works (cookies / plain downloads), just without tokens.
FROM node:22-slim AS pot
RUN apt-get update && apt-get install -y --no-install-recommends git ca-certificates && rm -rf /var/lib/apt/lists/*
RUN mkdir -p /pot && (git clone --depth 1 https://github.com/Brainicism/bgutil-ytdlp-pot-provider /tmp/bg \
    && cd /tmp/bg/server && npm ci && npx tsc && cp -r build node_modules package.json /pot/) || echo "bgutil build skipped"

# --- HyperFrames renders the animated reel titles (needs Node 22+ and a browser).
FROM node:22-slim AS hf
RUN npm install -g hyperframes@0.10.71

FROM python:3.12-slim

RUN apt-get update && apt-get install -y --no-install-recommends ffmpeg fonts-dejavu-core chromium \
    && rm -rf /var/lib/apt/lists/*
# node: runs the token generator and yt-dlp's JS challenge solver
COPY --from=pot /usr/local/bin/node /usr/local/bin/node
COPY --from=pot /pot /pot
COPY --from=hf /usr/local/lib/node_modules/hyperframes /usr/local/lib/node_modules/hyperframes
RUN ln -s ../lib/node_modules/hyperframes/$(node -p "require('/usr/local/lib/node_modules/hyperframes/package.json').bin.hyperframes") /usr/local/bin/hyperframes && hyperframes --version
ENV HYPERFRAMES_BROWSER_PATH=/usr/bin/chromium HYPERFRAMES_NO_TELEMETRY=1

WORKDIR /srv
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY app ./app
COPY scripts ./scripts

# Cloud Run: no Redis (jobs run through POST /internal/tick), ephemeral disk, hosted mode.
ENV CLIPD_MODE=hosted CLIPD_EAGER=1 MEDIA_ROOT=/tmp/media PYTHONUNBUFFERED=1
# Start the token generator (port 4416, if it was built) in the background, then the API.
CMD ["sh", "-c", "if [ -f /pot/build/main.js ]; then node /pot/build/main.js >/tmp/pot.log 2>&1 & fi; exec uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8080} --workers 1"]
