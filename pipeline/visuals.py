"""Step 3: download a stock clip for a keyword.

Uses Pixabay if PIXABAY_API_KEY is set, otherwise Pexels (PEXELS_API_KEY).
Landscape clips are center-cropped to vertical later in assemble.py.
"""
import os
import random
import requests


def _pixabay(keywords, used_ids, animation=False):
    params = {"key": os.environ["PIXABAY_API_KEY"], "q": keywords,
              "per_page": 20, "safesearch": "true"}
    if animation:
        params["video_type"] = "animation"
    r = requests.get(
        "https://pixabay.com/api/videos/",
        params=params,
        timeout=60,
    )
    r.raise_for_status()
    hits = [h for h in r.json().get("hits", []) if h["id"] not in used_ids]
    if not hits:
        return None, None
    hit = random.choice(hits[:10])
    for size in ("large", "medium", "small"):
        url = hit["videos"].get(size, {}).get("url")
        if url:
            return hit["id"], url
    return None, None


def _pexels(keywords, used_ids):
    r = requests.get(
        "https://api.pexels.com/videos/search",
        headers={"Authorization": os.environ["PEXELS_API_KEY"]},
        params={"query": keywords, "orientation": "portrait", "per_page": 15},
        timeout=60,
    )
    r.raise_for_status()
    videos = [v for v in r.json().get("videos", []) if v["id"] not in used_ids]
    if not videos:
        return None, None
    video = random.choice(videos[:8])
    files = [f for f in video["video_files"]
             if f.get("file_type") == "video/mp4" and f.get("height", 0) >= 1080]
    files.sort(key=lambda f: f["height"])
    chosen = files[0] if files else video["video_files"][0]
    return video["id"], chosen["link"]


def fetch_clip(keywords, out_path, used_ids, animation=False):
    use_pixabay = bool(os.environ.get("PIXABAY_API_KEY"))
    vid, url = (_pixabay(keywords, used_ids, animation) if use_pixabay
                else _pexels(keywords, used_ids))
    if not url and use_pixabay and animation:   # no cartoon match: try any clip
        vid, url = _pixabay(keywords, used_ids, False)
    if not url and use_pixabay and animation:
        vid, url = _pixabay("cartoon animation", used_ids, True)
    if not url:
        if keywords != "abstract background":  # fall back so the video still builds
            return fetch_clip("abstract background", out_path, used_ids)
        raise RuntimeError("No stock clips found")
    used_ids.add(vid)
    data = requests.get(url, timeout=180)
    data.raise_for_status()
    with open(out_path, "wb") as f:
        f.write(data.content)
    return out_path
