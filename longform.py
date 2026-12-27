"""Weekly long video (8-10 min): a story from the Quran / authentic Sunnah, Arabic narration,
faceless 3D scenes with a slow camera, Arabic captions, chapters. Run: python longform.py [--test]"""
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

import yaml

from pipeline import long_assemble as LA
from pipeline.long_stories import STORIES

STATE = Path("long_state.json")


def pick_story(forced=None):
    done = json.loads(STATE.read_text()).get("done", []) if STATE.exists() else []
    if forced:
        for s in STORIES:
            if s["id"] == forced:
                return s
        raise SystemExit(f"Unknown story id: {forced}")
    for s in STORIES:
        if s["id"] not in done:
            return s
    return STORIES[0]


def mark_done(sid):
    done = json.loads(STATE.read_text()).get("done", []) if STATE.exists() else []
    if sid not in done:
        done.append(sid)
    STATE.write_text(json.dumps({"done": done}, ensure_ascii=False, indent=1))


def mock_script():
    kinds = ["desert_day", "sea_day", "mountain", "stars", "garden", "cave"]
    return {"title": "قصة تجريبية", "description": "وصف تجريبي", "story": "test", "sources": "سورة الكهف",
            "scenes": [{"text": "كان يا ما كان في قديم الزمان، قصة عظيمة فيها عبرة لكل من يسمعها، فتعالوا نتعلم منها اليوم.",
                        "scene": kinds[i % 6], "chapter": ("المقدمة" if i == 0 else "الأحداث" if i == 3 else None)}
                       for i in range(6)]}


def main():
    test = "--test" in sys.argv
    cfg = yaml.safe_load(open("config.yaml"))
    lc = cfg.get("long", {})
    work = Path("work_long")
    shutil.rmtree(work, ignore_errors=True)
    work.mkdir()
    t0 = time.time()
    story = pick_story(os.environ.get("LONG_STORY") or None)
    print(f"Story: {story['id']} - {story['title']}", flush=True)

    if test:
        script = mock_script()
    else:
        from pipeline.longform_script import write_script
        script = write_script(cfg, story)
    scenes = script["scenes"]
    (work / "script.json").write_text(json.dumps(script, ensure_ascii=False, indent=1))

    # ---- voice (Arabic): one provider for the whole video
    from pipeline import tts
    vcfg = dict(cfg)
    vcfg["voice_order"] = lc.get("voice_order", ["gemini", "gtts"])
    vcfg["language_code"] = "ar"
    vcfg["tts_timeout"] = lc.get("tts_timeout", 120)
    vcfg["tts_attempts"] = lc.get("tts_attempts", 4)
    vcfg["tts_style"] = lc.get("tts_style", "")
    voice = lc.get("gemini_voice", "Charon")
    specs = [(s["text"], work / f"v_{i}.mp3", voice, 1.0) for i, s in enumerate(scenes)]
    if test:
        for text, p, _, _ in specs:
            subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i", "sine=f=250:d=4", str(p)], check=True)
        audios = [p for _, p, _, _ in specs]
    else:
        audios = None
        if os.environ.get("GEMINI_API_KEY") and "gemini" in vcfg["voice_order"]:
            try:
                audios = tts.gemini_batched(specs, vcfg, group=int(lc.get("tts_group", 8)))
                print(f"Voices: {len(audios)} lines made with gemini (batched)", flush=True)
            except Exception as e:
                print(f"Batched Gemini voice failed ({str(e)[:120]}); using the normal voice chain", flush=True)
        if audios is None:
            audios = tts.synthesize_all(specs, vcfg)
    lens = [LA.audio_len(a) for a in audios]
    print(f"Narration: {sum(lens) / 60:.1f} min", flush=True)

    # ---- pictures
    from pipeline import long_scenes
    sw, sh = int(lc.get("still_width", 2048)), int(lc.get("still_height", 1152))
    samples = int(lc.get("samples", 24))
    if test:
        sw, sh, samples = 640, 360, 8
    stills, counts = [], {}
    for i, s in enumerate(scenes):
        k = counts.get(s["scene"], 0)
        counts[s["scene"]] = k + 1
        out = work / f"still_{i}.png"
        try:
            long_scenes.render(s["scene"], k, out, sw, sh, samples)
        except Exception as e:
            print(f"Scene {i + 1} ({s['scene']}) failed: {str(e)[:120]}; using a desert instead", flush=True)
            long_scenes.render("desert_day", k, out, sw, sh, samples)
        stills.append(out)
        print(f"Picture {i + 1}/{len(scenes)} ({s['scene']}) {(time.time() - t0) / 60:.0f} min", flush=True)

    # ---- video
    font = LA._font()
    clips, starts, t = [], [], 0.0
    for i, (s, a, ln) in enumerate(zip(scenes, audios, lens)):
        dur = ln + (1.2 if i == len(scenes) - 1 else 0.5)
        clips.append(LA.build_scene_clip(stills[i], a, s["text"], dur, ln, i, work, font, LA.MOVES[i % len(LA.MOVES)]))
        starts.append(t)
        t += dur
        if i % 8 == 7:
            print(f"Video {i + 1}/{len(scenes)} {(time.time() - t0) / 60:.0f} min", flush=True)
    final = work / "final.mp4"
    LA.join(clips, final, work)
    thumb = LA.thumbnail(stills[0], script["title"], work / "thumb.jpg", font)
    print(f"Video ready: {t / 60:.1f} min, {final.stat().st_size / 1e6:.0f} MB", flush=True)

    # ---- description with chapters
    ch = [(starts[i], s["chapter"]) for i, s in enumerate(scenes) if s.get("chapter")]
    keep, last = [], -99
    for tm, name in ch:
        if tm - last >= 12:
            keep.append((tm, name))
            last = tm
    chap = ""
    if len(keep) >= 3 and keep[0][0] == 0:
        chap = "\n".join(f"{int(tm // 60)}:{int(tm % 60):02d} {name}" for tm, name in keep)
    desc = (script.get("description", "") + "\n\n" + chap + "\n\nالمصادر: " + script["sources"] +
            "\n\nالقصة مروية بتصرف وبأسلوب مبسط من المصادر المذكورة، ولا تغني عن الرجوع إلى كتب التفسير والسنة.\n\n"
            "#قصص_إسلامية #قصص_القرآن #قصص_الأنبياء").strip()
    (work / "description.txt").write_text(desc, encoding="utf-8")
    if test or os.environ.get("LONG_NO_UPLOAD"):
        print("Not uploading (test).", flush=True)
        return
    from pipeline.upload import upload, set_thumbnail
    ycfg = {"youtube": {"tags": lc.get("tags", []), "category_id": lc.get("category_id", "27"),
                        "privacy_status": os.environ.get("LONG_PRIVACY") or lc.get("privacy_status", "private"),
                        "shorts": False, "made_for_kids": lc.get("made_for_kids", False)}}
    vid = upload(final, script["title"], desc, ycfg)
    print(f"Uploaded: https://youtu.be/{vid} ({ycfg['youtube']['privacy_status']})", flush=True)
    set_thumbnail(vid, thumb)
    mark_done(story["id"])


if __name__ == "__main__":
    main()
