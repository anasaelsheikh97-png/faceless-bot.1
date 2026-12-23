"""Run the whole pipeline: script -> voice -> visuals -> video -> upload."""
import argparse
import json
import shutil
from datetime import datetime
from pathlib import Path

import yaml
from dotenv import load_dotenv

from pipeline.script_gen import generate_script
from pipeline.tts import synthesize
from pipeline.visuals import fetch_clip
from pipeline.assemble import build_segment, join_segments
from pipeline.upload import upload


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

    used, segments = set(), []
    for i, line in enumerate(script["lines"]):
        audio = synthesize(line["text"], work / f"voice_{i}.mp3", cfg)
        clip = fetch_clip(line["keywords"], work / f"clip_{i}.mp4", used,
                          animation=cfg.get("style") == "story")
        segments.append(build_segment(clip, audio, line["text"], work, i, cfg))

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
