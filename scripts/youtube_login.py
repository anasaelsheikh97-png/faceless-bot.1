"""One-time YouTube login that runs inside GitHub Actions (no computer needed).

Reads GOOGLE_CLIENT_ID / GOOGLE_CLIENT_SECRET from the environment, prints a code
to enter at google.com/device, waits for approval, then writes the text for the
YT_TOKEN_JSON secret into the job summary only (never into the log).
"""
import json
import os
import sys
import time

import requests

SCOPE = "https://www.googleapis.com/auth/youtube"
CLIENT_ID = os.environ["GOOGLE_CLIENT_ID"].strip()
CLIENT_SECRET = os.environ["GOOGLE_CLIENT_SECRET"].strip()


def say(text=""):
    print(text, flush=True)


dev = requests.post("https://oauth2.googleapis.com/device/code",
                    data={"client_id": CLIENT_ID, "scope": SCOPE}, timeout=30).json()
if "error" in dev:
    sys.exit(f"Google refused the request: {dev}")

say("=" * 60)
say(f"1) Open on your phone:  {dev['verification_url']}")
say(f"2) Enter this code:     {dev['user_code']}")
say("3) Choose the Google account that owns your YouTube channel and allow access.")
say("   If you see 'Google hasn't verified this app': Advanced > continue.")
say("=" * 60)
say("Waiting for approval (up to 15 minutes)...")

interval = dev.get("interval", 5)
deadline = time.time() + min(dev["expires_in"], 900)
tokens = None
while time.time() < deadline:
    time.sleep(interval)
    data = requests.post("https://oauth2.googleapis.com/token", data={
        "client_id": CLIENT_ID, "client_secret": CLIENT_SECRET,
        "device_code": dev["device_code"],
        "grant_type": "urn:ietf:params:oauth:grant-type:device_code"}, timeout=30).json()
    if "access_token" in data:
        tokens = data
        break
    err = data.get("error")
    if err == "authorization_pending":
        continue
    if err == "slow_down":
        interval += 5
        continue
    sys.exit(f"Login failed: {data}")
if not tokens or not tokens.get("refresh_token"):
    sys.exit("No approval received in time (or no refresh token). Run the workflow again.")

me = requests.get("https://www.googleapis.com/youtube/v3/channels",
                  params={"part": "snippet", "mine": "true"},
                  headers={"Authorization": "Bearer " + tokens["access_token"]},
                  timeout=30).json()
items = me.get("items", [])
channel = items[0]["snippet"]["title"] if items else "NOT FOUND (no channel on this account?)"
say(f"Approved. Channel: {channel}")

secret = json.dumps({
    "token": tokens["access_token"], "refresh_token": tokens["refresh_token"],
    "token_uri": "https://oauth2.googleapis.com/token",
    "client_id": CLIENT_ID, "client_secret": CLIENT_SECRET, "scopes": [SCOPE],
})
summary = os.environ.get("GITHUB_STEP_SUMMARY")
text = (f"## YouTube login done\n\nChannel: **{channel}**\n\n"
        "Copy this whole block into the repo secret `YT_TOKEN_JSON`, then **delete this workflow run**.\n\n"
        f"```\n{secret}\n```\n")
if summary:
    open(summary, "a").write(text)
    say("Open the run's Summary page to copy the secret text. It is not shown in this log.")
else:
    say(text)
