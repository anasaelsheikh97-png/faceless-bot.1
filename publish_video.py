"""Change one uploaded video's privacy (private / unlisted / public). Usage: python publish_video.py VIDEO_ID public"""
import json, os, sys
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build

vid, privacy = sys.argv[1], sys.argv[2]
info = json.loads(os.environ["YT_TOKEN_JSON"])
yt = build("youtube", "v3", credentials=Credentials.from_authorized_user_info(info))
cur = yt.videos().list(part="status", id=vid).execute()["items"][0]["status"]
cur["privacyStatus"] = privacy
cur["selfDeclaredMadeForKids"] = False
yt.videos().update(part="status", body={"id": vid, "status": cur}).execute()
print("OK:", vid, "->", privacy)
