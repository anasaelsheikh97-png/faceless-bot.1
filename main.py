"""Run the whole pipeline: script -> voice -> visuals -> video -> upload."""
import argparse
import json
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


def _voices(script):
    """speaker name (lower) -> (gemini voice, fallback pitch)."""
    out = {"pete": ("Puck", 1.0)}
    chars = [c for c in script.get("characters", []) if isinstance(c, dict) and c.get("name")]
    m = f = 0
    for c in [c for c in chars if c["name"].strip().lower() != "pete"][:3]:
        if str(c.get("gender", "m")).lower().startswith("f"):
            out[c["name"].strip().lower()] = (FEMALE_VOICES[f % len(FEMALE_VOICES)], 1.12 + 0.04 * (f % 3))
            f += 1
        else:
            out[c["name"].strip().lower()] = (MALE_VOICES[m % len(MALE_VOICES)], 0.86 + 0.05 * (m % 3))
            m += 1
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
            if i == 0 and rule and cfg.get("show_rule_card", False):
                ov.append((rule_card(work / "rule.png", rule), 0.15, min(2.4, durs[i] - 0.1), 0.34))
            if i == tw_i:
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

    script = generate_script(cfg, history)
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
    print("Video:", final)

    if not args.dry_run:
        vid = upload(final, script["title"], script["description"], cfg)
        print("Uploaded: https://youtube.com/shorts/" + vid)

    history.append(script["topic"])
    hist_path.write_text(json.dumps(history, indent=2))


if __name__ == "__main__":
    main()
