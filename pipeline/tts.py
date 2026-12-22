"""Step 2: narration audio. Chain: ElevenLabs -> Gemini TTS -> gTTS -> Edge TTS.
Once a provider fails (e.g. free-plan limits) the next one is used for the rest of the run."""
import base64
import os
import subprocess
import time

import requests

_dead = set()


def _eleven(text, out_path, cfg):
    voice = cfg["models"]["elevenlabs_voice_id"]
    r = requests.post(
        f"https://api.elevenlabs.io/v1/text-to-speech/{voice}",
        headers={"xi-api-key": os.environ["ELEVENLABS_API_KEY"], "Accept": "audio/mpeg"},
        json={"text": text, "model_id": cfg["models"]["tts_model"]},
        timeout=120,
    )
    if r.status_code >= 400:
        raise RuntimeError(f"ElevenLabs error {r.status_code}: {r.text[:200]}")
    open(out_path, "wb").write(r.content)


def _gemini(text, out_path, cfg):
    model = cfg["models"].get("gemini_tts_model", "gemini-2.5-flash-preview-tts")
    voice = cfg["models"].get("gemini_voice", "Kore")
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
    body = {
        "contents": [{"parts": [{"text": text}]}],
        "generationConfig": {
            "responseModalities": ["AUDIO"],
            "speechConfig": {"voiceConfig": {"prebuiltVoiceConfig": {"voiceName": voice}}},
        },
    }
    last = None
    for attempt in range(4):
        r = requests.post(url, headers={"x-goog-api-key": os.environ["GEMINI_API_KEY"]},
                          json=body, timeout=90)
        if r.status_code == 200:
            try:
                parts = r.json()["candidates"][0]["content"]["parts"]
                pcm = base64.b64decode(next(p["inlineData"]["data"] for p in parts if "inlineData" in p))
            except Exception as e:
                last = f"bad response: {e}"
                time.sleep(3)
                continue
            raw = str(out_path) + ".pcm"
            open(raw, "wb").write(pcm)
            subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "s16le", "-ar", "24000",
                            "-ac", "1", "-i", raw, str(out_path)], check=True)
            os.remove(raw)
            return
        last = f"{r.status_code}: {r.text[:150]}"
        if r.status_code in (429, 500, 503):
            time.sleep(20 if r.status_code == 429 else 5)
            continue
        break
    raise RuntimeError(f"Gemini TTS error {last}")


def _gtts(text, out_path, cfg):
    from gtts import gTTS
    gTTS(text, lang=cfg.get("language_code", "en")).save(str(out_path))


def _edge(text, out_path, cfg):
    import asyncio
    import edge_tts
    v = cfg["models"].get("edge_voice", "en-US-AndrewNeural")

    async def run():
        await edge_tts.Communicate(text, v).save(str(out_path))
    asyncio.run(run())


def synthesize(text, out_path, cfg):
    chain = [("elevenlabs", "ELEVENLABS_API_KEY", _eleven),
             ("gemini", "GEMINI_API_KEY", _gemini),
             ("gtts", None, _gtts),
             ("edge", None, _edge)]
    errors = []
    for name, env, fn in chain:
        if name in _dead or (env and not os.environ.get(env)):
            continue
        try:
            fn(text, out_path, cfg)
            if os.path.exists(out_path) and os.path.getsize(out_path) > 1000:
                return out_path
            raise RuntimeError("empty audio")
        except Exception as e:
            print(f"Voice provider {name} failed: {str(e)[:200]}")
            errors.append(name)
            _dead.add(name)
    raise RuntimeError("All voice providers failed: " + ", ".join(errors))
