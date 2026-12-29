"""Run the whole pipeline: script -> voice -> visuals -> video -> upload."""
import argparse
import json
import os
import shutil
from datetime import datetime
from pathlib import Path

import yaml
from dotenv import load_dotenv

from pipeline.script_gen import generate_script
from pipeline.tts import synthesize, synthesize_all
from pipeline.visuals import fetch_clip
from pipeline.assemble import audio_duration, build_segment, join_segments
from pipeline.upload import upload
from pipeline.characters import make_sprites, normalize


MALE_VOICES = ["Charon", "Fenrir", "Orus", "Iapetus", "Algenib", "Umbriel"]  # Pete uses "Puck"
FEMALE_VOICES = ["Kore", "Aoede", "Leda", "Zephyr", "Callirrhoe", "Autonoe"]
PETE_LOOK = {"skin": "light", "hair": "red", "hair_style": "spiky", "shirt": "white", "accessory": "none"}


def _build_cast(script, work, style="blocky"):
    """name -> {sprites, voice, pitch}. Pete (the narrator) is always in the cast."""
    chars = [c for c in script.get("characters", []) if isinstance(c, dict) and c.get("name")]
    chars = [c for c in chars if c["name"].strip().lower() != "pete"][:4]
    cast, m, f = {}, 0, 0
    pete_sprites = make_sprites("Pete", normalize(PETE_LOOK, 0), work, style)
    cast["pete"] = {"sprites": pete_sprites, "voice": "Puck", "pitch": 1.0, "slot": "center", "key": "pete"}
    for i, c in enumerate(chars, start=1):
        female = str(c.get("gender", "m")).lower().startswith("f")
        if female:
            voice, pitch = FEMALE_VOICES[f % len(FEMALE_VOICES)], 1.12 + 0.04 * (f % 3)
            f += 1
        else:
            voice, pitch = MALE_VOICES[m % len(MALE_VOICES)], 0.86 + 0.05 * (m % 3)
            m += 1
        key = c["name"].strip().lower()
        cast[key] = {
            "sprites": make_sprites(c["name"], normalize(c, i), work, style),
            "voice": voice, "pitch": pitch, "key": key,
            "slot": "left" if i % 2 == 1 else "right"}
    return cast


def _speaker(line, cast):
    name = str(line.get("speaker", "Pete")).strip().lower()
    return cast.get(name) or cast["pete"]


MAYOR = {"name": "Mayor", "gender": "m", "age": "adult", "skin": "light", "hair": "gray",
         "hair_style": "bald", "shirt": "red", "accessory": "hat"}
MIA = {"name": "Mia", "gender": "f", "age": "kid", "skin": "tan", "hair": "black",
       "hair_style": "long", "shirt": "purple", "accessory": "none"}


def ensure_series_cast(script):
    """Recurring cast: Mia (the kid) and the Mayor (who makes a new law every day) always look the same."""
    chars = [c for c in script.get("characters", []) if isinstance(c, dict)]
    out = []
    for fixed in (MIA, MAYOR):
        old = next((c for c in chars if str(c.get("name", "")).strip().lower() == fixed["name"].lower()), None)
        item = dict(fixed)
        if old and old.get("holds"):
            item["holds"] = old["holds"]
        out.append(item)
    others = [c for c in chars if str(c.get("name", "")).strip().lower() not in ("mia", "mayor", "pete")]
    script["characters"] = (out + others)[:4]
    return script


def canonical_speakers(script):
    """Make every line's speaker exactly 'Pete' or a cast name, so a character never gets Pete's
    voice/picture by mistake ('Judge Brown' -> 'Judge', 'Everyone' -> the previous speaker)."""
    cast = [str(c["name"]).strip() for c in script.get("characters", [])
            if isinstance(c, dict) and c.get("name") and str(c["name"]).strip().lower() != "pete"]
    low = {n.lower(): n for n in cast}
    prev = None
    for line in script["lines"]:
        sp = str(line.get("speaker", "Pete")).strip()
        k = sp.lower()
        if k == "pete":
            line["speaker"] = "Pete"
            continue
        hit = low.get(k)
        if not hit:
            hit = next((n for lk, n in low.items() if lk in k or k in lk), None)
        if not hit:
            first = k.split()[0] if k.split() else ""
            hit = next((n for lk, n in low.items() if lk.split()[0] == first), None)
        if not hit:      # unknown label (e.g. "Crowd"): the character who did NOT speak last
            others = [n for n in cast if n != prev] or cast
            hit = others[0] if others else "Pete"
        line["speaker"] = hit
        prev = hit if hit != "Pete" else prev
    return script


# age -> (kokoro-ish profile: speed, pitch). The voice list per gender/age keeps characters distinct.
KID_M, KID_F = ["Algenib", "Orus"], ["Zephyr", "Autonoe"]
ADULT_M, ADULT_F = ["Fenrir", "Iapetus", "Umbriel"], ["Kore", "Aoede", "Callirrhoe"]
OLD_M, OLD_F = ["Charon", "Umbriel"], ["Leda", "Autonoe"]
AGE_TUNE = {"kid": (1.06, 1.16), "teen": (1.04, 1.07), "adult": (1.0, 1.0), "old": (0.96, 0.93)}


def _voices(script):
    """speaker name (lower) -> (voice string, fallback pitch). The voice string is
    'Name|speed|pitch' (age tuning for Kokoro; other providers use only the name)."""
    if "_voice_map" in script:          # decided once per video (the pools are shuffled)
        return script["_voice_map"]
    out = {"pete": ("Puck|1.0|1.0", 1.0),
           "mia": ("Autonoe|1.06|1.16", 1.3), "mayor": ("Fenrir|0.97|0.93", 0.84)}   # fixed series voices
    chars = [c for c in script.get("characters", []) if isinstance(c, dict) and c.get("name")]
    used = {"Puck", "Autonoe", "Fenrir"}
    for c in [c for c in chars if c["name"].strip().lower() not in ("pete", "mia", "mayor")][:4]:
        fem = str(c.get("gender", "m")).lower().startswith("f")
        age = str(c.get("age", "adult")).lower()
        age = age if age in AGE_TUNE else "adult"
        pool = ({"kid": KID_F, "teen": KID_F, "adult": ADULT_F, "old": OLD_F} if fem else
                {"kid": KID_M, "teen": KID_M, "adult": ADULT_M, "old": OLD_M})[age]
        pool = pool + (FEMALE_VOICES if fem else MALE_VOICES)
        import random
        head = pool[:len(pool) - len(FEMALE_VOICES if fem else MALE_VOICES)]
        random.shuffle(head)           # vary which voice each kind of character gets, video to video
        pool = head + pool[len(head):]
        name = next((v for v in pool if v not in used), pool[0])
        used.add(name)
        spd, pit = AGE_TUNE[age]
        base = (1.14 if fem else 0.90)
        out[c["name"].strip().lower()] = (f"{name}|{spd}|{pit}", base * (pit if age != "adult" else 1.0))
    script["_voice_map"] = out
    return out


def make_3d_segments(script, cfg, work):
    """Voices first (to know each line's length), then 3D render, then captions."""
    from pipeline.render3d import render_story   # needs the bpy package
    voices = _voices(script)
    specs = []
    for i, line in enumerate(script["lines"]):
        voice, pitch = voices.get(str(line.get("speaker", "Pete")).strip().lower(), voices["pete"])
        specs.append((line["text"], work / f"voice_{i}.mp3", voice, pitch))
    audios = synthesize_all(specs, cfg)
    durs = [audio_duration(a) + 0.25 for a in audios]
    clips = render_story(script, durs, work, cfg)
    from pipeline.overlays import rule_card, twist_banner
    rule = str(script.get("rule", "")).strip()
    tw_i = next((i for i, l in enumerate(script["lines"]) if l.get("twist")), len(script["lines"]) - 1)
    segs = []
    for i, (c, a, line) in enumerate(zip(clips, audios, script["lines"])):
        ov = []
        try:
            if script.get("_day"):
                from pipeline.overlays import day_pill
                ov.append((day_pill(work / "day.png", script["_day"]), 0, durs[i], 0.235, True, 0.62))
            if i == 0 and rule and cfg.get("show_rule_card", False):
                ov.append((rule_card(work / "rule.png", rule), 0.15, min(2.4, durs[i] - 0.1), 0.34))
            if i == tw_i and cfg.get("show_twist_banner", False):
                ov.append((twist_banner(work / "twist.png"), 0.1, min(1.5, durs[i] - 0.1), 0.40))
        except Exception as e:
            print("overlay skipped:", e, flush=True)
            ov = []
        segs.append(build_segment(c, a, line["text"], work, i, cfg, plain=True, cap_y="h*0.14",
                                  overlays=ov or None))
    return segs


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true", help="make the video but do not upload")
    args = ap.parse_args()

    load_dotenv()
    cfg = yaml.safe_load(open("config.yaml"))
    hist_path = Path(cfg["history_file"])
    history = json.loads(hist_path.read_text()) if hist_path.exists() else []

    fmt = os.environ.get("VIDEO_FORMAT", "town").strip().lower()      # town = the daily series, open = any other idea
    cfg["_format"] = fmt
    if fmt == "open":                  # stand-alone stories: normal rooms, no crowd, no Day counter
        cfg["fixed_town"], cfg["plain_background"] = False, False
        cfg["video"]["crowd"] = 0
    sp = Path("series.json")
    day = (json.loads(sp.read_text()).get("day", 0) if sp.exists() else 0) + 1
    cfg["_day"] = day
    script = generate_script(cfg, history)
    if cfg.get("style") == "story" and fmt == "open":
        canonical_speakers(script)
    elif cfg.get("style") == "story":
        ensure_series_cast(script)
        canonical_speakers(script)
        script["_day"] = day
        law = str(script.get("law") or script.get("rule") or script.get("topic", "")).strip().rstrip(".")
        law = law[0].upper() + law[1:] if law else ""
        script["title"] = f"In This Town, Day {day}: {law}"[:100]
        script["description"] = (f"Day {day} in This Town: the Mayor made a new law and everyone must follow it! "
                                 + str(script.get("description", "")))[:900]
    print("Topic:", script["topic"])

    work = Path("work"); shutil.rmtree(work, ignore_errors=True); work.mkdir()
    out_dir = Path("output"); out_dir.mkdir(exist_ok=True)

    segments = None
    story = cfg.get("style") == "story" and cfg.get("characters", True)
    if story and cfg.get("visuals", "2d") == "3d":
        try:
            segments = make_3d_segments(script, cfg, work)
        except Exception as e:   # never lose the video: fall back to the 2D look
            print(f"3D render failed ({type(e).__name__}: {str(e)[:300]}); using the 2D look instead", flush=True)
            segments = None
    if segments is None:
        used, segments = set(), []
        cast = _build_cast(script, work, cfg.get("character_style", "blocky")) if story else {}
        last_other = None
        whos = [_speaker(l, cast) if story else None for l in script["lines"]]
        audios2d = synthesize_all(
            [(l["text"], work / f"voice_{i}.mp3", w["voice"] if w else None, w["pitch"] if w else 1.0)
             for i, (l, w) in enumerate(zip(script["lines"], whos))], cfg)
        for i, line in enumerate(script["lines"]):
            who = whos[i]
            audio = audios2d[i]
            clip = fetch_clip(line["keywords"], work / f"clip_{i}.mp4", used,
                              animation=cfg.get("style") == "story")
            actor, listener = None, None
            if who:
                actor = {"sprites": who["sprites"], "slot": who["slot"]}
                if who["key"] != "pete" and last_other and last_other["key"] != who["key"]:
                    listener = last_other["sprites"]
                if who["key"] != "pete":
                    last_other = who
            segments.append(build_segment(clip, audio, line["text"], work, i, cfg,
                                          actor=actor, listener=listener))

    stamp = datetime.now().strftime("%Y%m%d-%H%M")
    final = join_segments(segments, out_dir / f"short-{stamp}.mp4", work)
    if cfg.get("sound_bed", True):
        try:
            from pipeline.sfx import add_bed
            t, cuts = 0.0, []
            for sg in segments:
                cuts.append(t)
                t += audio_duration(str(sg))
            final = add_bed(final, out_dir / f"short-{stamp}-mix.mp4", work, cuts, cfg.get("music_query", "calm happy ukulele"))
        except Exception as e:
            print("Sound bed skipped:", str(e)[:120])
    print("Video:", final)

    if not args.dry_run:
        vid = upload(final, script["title"], script["description"], cfg)
        print("Uploaded: https://youtube.com/shorts/" + vid)
        try:
            from pipeline.thumbnail import make as make_thumb
            from pipeline.upload import set_thumbnail
            raw = work / "clip3d_1.mp4"
            if raw.exists():
                set_thumbnail(vid, make_thumb(raw, script["title"], work / "thumb.jpg"))
        except Exception as e:
            print("Thumbnail skipped:", e)

    if not args.dry_run and fmt == "town":
        sp.write_text(json.dumps({"day": day}))
    history.append(script["topic"])
    hist_path.write_text(json.dumps(history, indent=2))
    try:     # log which look/voices each video used, so views can be compared with the design later
        from pipeline import render3d
        vp = Path("variants.json")
        log = json.loads(vp.read_text()) if vp.exists() else []
        log.append({"date": stamp, "format": fmt, "video": vid if not args.dry_run else None, "topic": script["topic"],
                    "backdrop": render3d.PLAIN["idx"], "voices": {k: v[0] for k, v in _voices(script).items()},
                    "characters": [{k: c.get(k) for k in ("name", "age", "gender", "holds")}
                                   for c in script.get("characters", []) if isinstance(c, dict)]})
        vp.write_text(json.dumps(log, indent=1))
    except Exception as e:
        print("variant log skipped:", e)


if __name__ == "__main__":
    main()
