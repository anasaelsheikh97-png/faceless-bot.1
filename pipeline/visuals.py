"""Step 3: download a portrait stock clip from Pexels for a keyword."""
import os
import random
import requests


def fetch_clip(keywords, out_path, used_ids):
    r = requests.get(
        "https://api.pexels.com/videos/search",
        headers={"Authorization": os.environ["PEXELS_API_KEY"]},
        params={"query": keywords, "orientation": "portrait", "per_page": 15},
        timeout=60,
    )
    r.raise_for_status()
    videos = [v for v in r.json().get("videos", []) if v["id"] not in used_ids]
    if not videos:  # fall back to a generic query so the video still builds
        if keywords != "abstract background":
            return fetch_clip("abstract background", out_path, used_ids)
        raise RuntimeError("No Pexels clips found")
    video = random.choice(videos[:8])
    used_ids.add(video["id"])
    files = [f for f in video["video_files"]
             if f.get("file_type") == "video/mp4" and f.get("height", 0) >= 1080]
    files.sort(key=lambda f: f["height"])
    chosen = files[0] if files else video["video_files"][0]
    data = requests.get(chosen["link"], timeout=180)
    data.raise_for_status()
    with open(out_path, "wb") as f:
        f.write(data.content)
    return out_path
