"""Step 2: turn each narration line into an mp3 with ElevenLabs."""
import os
import requests


def synthesize(text, out_path, cfg):
    voice = cfg["models"]["elevenlabs_voice_id"]
    r = requests.post(
        f"https://api.elevenlabs.io/v1/text-to-speech/{voice}",
        headers={"xi-api-key": os.environ["ELEVENLABS_API_KEY"],
                 "Accept": "audio/mpeg"},
        json={"text": text, "model_id": cfg["models"]["tts_model"]},
        timeout=120,
    )
    if r.status_code >= 400:
        raise RuntimeError(f"ElevenLabs error {r.status_code}: {r.text[:300]}")
    with open(out_path, "wb") as f:
        f.write(r.content)
    return out_path
