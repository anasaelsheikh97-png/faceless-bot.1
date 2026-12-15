"""Step 5: upload to YouTube using the Data API."""
import json
import os
from google.oauth2.credentials import Credentials
from google.auth.transport.requests import Request
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload

SCOPES = ["https://www.googleapis.com/auth/youtube.upload"]


def _credentials():
    if os.path.exists("token.json"):
        creds = Credentials.from_authorized_user_file("token.json", SCOPES)
    elif os.environ.get("YT_TOKEN_JSON"):
        creds = Credentials.from_authorized_user_info(
            json.loads(os.environ["YT_TOKEN_JSON"]), SCOPES)
    else:
        raise RuntimeError("No YouTube credentials. Run: python auth_youtube.py")
    if not creds.valid:
        creds.refresh(Request())
    return creds


def upload(video_path, title, description, cfg):
    yt = build("youtube", "v3", credentials=_credentials())
    body = {
        "snippet": {
            "title": title[:100],
            "description": description + "\n\n#Shorts",
            "tags": cfg["youtube"]["tags"],
            "categoryId": cfg["youtube"]["category_id"],
        },
        "status": {"privacyStatus": cfg["youtube"]["privacy_status"],
                   "selfDeclaredMadeForKids": False},
    }
    req = yt.videos().insert(part="snippet,status", body=body,
                             media_body=MediaFileUpload(str(video_path), resumable=True))
    resp = None
    while resp is None:
        _, resp = req.next_chunk()
    return resp["id"]
