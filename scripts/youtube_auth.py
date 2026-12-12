"""One-time OAuth. Run from project root: python -m scripts.youtube_auth"""
from google_auth_oauthlib.flow import InstalledAppFlow

from app.config import settings

# upload for videos.insert; readonly for search.list / videos.list
SCOPES = [
    "https://www.googleapis.com/auth/youtube.upload",
    "https://www.googleapis.com/auth/youtube.readonly",
]

flow = InstalledAppFlow.from_client_secrets_file(settings.youtube_client_secrets_file, SCOPES)
creds = flow.run_local_server(port=0)
with open(settings.youtube_token_file, "w") as f:
    f.write(creds.to_json())
print(f"Token saved to {settings.youtube_token_file}")
