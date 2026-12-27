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
        creds = Credentials.from_authorized_user_file("token.json")
    elif os.environ.get("YT_TOKEN_JSON"):
        info = json.loads(os.environ["YT_TOKEN_JSON"])
        env_id = os.environ.get("GOOGLE_CLIENT_ID", "").strip()
        env_secret = os.environ.get("GOOGLE_CLIENT_SECRET", "").strip()
        tok_id = str(info.get("client_id", "")).strip()
        print("Token JSON keys:", sorted(info.keys()))
        print("Token client_id:", tok_id[:20] + "...", "| matches GOOGLE_CLIENT_ID secret:",
              tok_id == env_id if env_id else "secret not set")
        if env_id and env_secret and tok_id != env_id:
            print("Using GOOGLE_CLIENT_ID/SECRET from repo secrets instead of the token's client.")
            info["client_id"], info["client_secret"] = env_id, env_secret
        creds = Credentials.from_authorized_user_info(info)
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
            "description": description + ("\n\n#Shorts" if cfg["youtube"].get("shorts", True) else ""),
            "tags": cfg["youtube"]["tags"],
            "categoryId": cfg["youtube"]["category_id"],
        },
        "status": {"privacyStatus": cfg["youtube"]["privacy_status"],
                   "selfDeclaredMadeForKids": bool(cfg["youtube"].get("made_for_kids", False))},
    }
    req = yt.videos().insert(part="snippet,status", body=body,
                             media_body=MediaFileUpload(str(video_path), resumable=True))
    resp = None
    while resp is None:
        _, resp = req.next_chunk()
    return resp["id"]


def set_thumbnail(video_id, image_path):
    """Needs a verified channel; failures are non-fatal."""
    try:
        yt = build("youtube", "v3", credentials=_credentials())
        yt.thumbnails().set(videoId=video_id,
                            media_body=MediaFileUpload(str(image_path), mimetype="image/jpeg")).execute()
        print("Thumbnail set.")
    except Exception as e:
        print("Thumbnail not set (channel may need phone verification):", str(e)[:200])
