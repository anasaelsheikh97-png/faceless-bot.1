"""Sound bed for the videos: soft sound effects on the cuts + quiet background music.
Effects are synthesised with ffmpeg (no licence issues). Music is searched on Openverse (CC0 / public domain only);
if the search or download fails the video simply keeps its voice and effects."""
import os
import random
import subprocess
import requests

OPENVERSE = "https://api.openverse.org/v1/audio/"


def _ff(args):
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error"] + args, check=True)


def make_effects(workdir):
    """pop, whoosh, ding as small wav files"""
    out = {}
    out["pop"] = str(workdir / "fx_pop.wav")
    _ff(["-f", "lavfi", "-i", "sine=f=520:d=0.12", "-af", "afade=t=out:st=0:d=0.12,volume=0.9,aresample=44100", out["pop"]])
    out["whoosh"] = str(workdir / "fx_whoosh.wav")
    _ff(["-f", "lavfi", "-i", "anoisesrc=d=0.5:c=pink:a=0.5", "-af",
         "highpass=f=400,lowpass=f=5000,afade=t=in:st=0:d=0.25,afade=t=out:st=0.25:d=0.25,aresample=44100", out["whoosh"]])
    out["ding"] = str(workdir / "fx_ding.wav")
    _ff(["-f", "lavfi", "-i", "sine=f=1318:d=0.6", "-af", "afade=t=out:st=0:d=0.6,aresample=44100", out["ding"]])
    return out


def fetch_music(workdir, query="calm happy ukulele", min_s=20):
    """first CC0 / public-domain track from Openverse. Returns a local path or None."""
    try:
        for lic in ("cc0", "pdm"):
            r = requests.get(OPENVERSE, params={"q": query, "license": lic, "category": "music", "page_size": 15},
                             headers={"User-Agent": "faceless-bot/1.0"}, timeout=30)
            if r.status_code != 200:
                continue
            res = [x for x in r.json().get("results", []) if x.get("url") and (x.get("duration") or 0) >= min_s * 1000]
            random.shuffle(res)
            for x in res[:4]:
                try:
                    a = requests.get(x["url"], timeout=60, headers={"User-Agent": "faceless-bot/1.0"})
                    if a.status_code == 200 and len(a.content) > 50000:
                        p = workdir / "music_src"
                        p.write_bytes(a.content)
                        print(f"Music: {x.get('title')} ({lic}) {x.get('foreign_landing_url', '')}", flush=True)
                        return str(p)
                except Exception:
                    continue
    except Exception as e:
        print(f"Music search failed: {str(e)[:100]}", flush=True)
    return None


def add_bed(video, out_path, workdir, cut_times, music_query="calm happy ukulele", music_vol=0.09, fx_vol=0.35):
    """mix effects at `cut_times` (seconds) and quiet music under the video. Returns out_path, or video on any failure."""
    try:
        fx = make_effects(workdir)
        music = fetch_music(workdir, music_query)
        inputs = ["-i", str(video)]
        filters, mix = [], ["[0:a]volume=1.0[v0]"]
        labels = ["[v0]"]
        n = 1
        for k, t in enumerate(cut_times[:60]):
            kind = "whoosh" if k % 4 == 3 else "pop"
            inputs += ["-i", fx[kind]]
            ms = int(max(0, t) * 1000)
            filters.append(f"[{n}:a]adelay={ms}|{ms},volume={fx_vol}[f{n}]")
            labels.append(f"[f{n}]")
            n += 1
        if music:
            inputs += ["-stream_loop", "-1", "-i", music]
            filters.append(f"[{n}:a]volume={music_vol},aresample=44100[m]")
            labels.append("[m]")
        fc = ";".join(mix + filters) + ";" + "".join(labels) + f"amix=inputs={len(labels)}:duration=first:normalize=0[a]"
        _ff(inputs + ["-filter_complex", fc, "-map", "0:v", "-map", "[a]", "-c:v", "copy", "-c:a", "aac", "-b:a", "160k",
                      "-shortest", str(out_path)])
        return out_path
    except Exception as e:
        print(f"Sound bed skipped: {str(e)[:150]}", flush=True)
        return video
