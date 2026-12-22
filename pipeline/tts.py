"""Step 2: turn each narration line into an mp3 with ElevenLabs."""
import os
import requests

_voice_cache = {}


def _headers():
    return {"xi-api-key": os.environ["ELEVENLABS_API_KEY"]}


def _account_voices():
    """Voices this account may use via the API (free plans can't use library voices)."""
    r = requests.get("https://api.elevenlabs.io/v1/voices", headers=_headers(), timeout=60)
    if r.status_code >= 400:
        return []
    voices = r.json().get("voices", [])
    # prefer premade/default voices, then anything the account owns
    voices.sort(key=lambda v: 0 if v.get("category") == "premade" else 1)
    return [v["voice_id"] for v in voices]


def _post(voice, text, cfg):
    return requests.post(
        f"https://api.elevenlabs.io/v1/text-to-speech/{voice}",
        headers={**_headers(), "Accept": "audio/mpeg"},
        json={"text": text, "model_id": cfg["models"]["tts_model"]},
        timeout=120,
    )


def _edge(text, out_path, cfg):
    import asyncio
    import edge_tts
    v = cfg["models"].get("edge_voice", "en-US-AndrewNeural")

    async def run():
        await edge_tts.Communicate(text, v).save(str(out_path))
    asyncio.run(run())
    return out_path


def synthesize(text, out_path, cfg):
    if _voice_cache.get("edge"):
        return _edge(text, out_path, cfg)
    try:
        return _eleven(text, out_path, cfg)
    except Exception as e:
        print(f"ElevenLabs unavailable ({str(e)[:120]}); using free Edge voice")
        _voice_cache["edge"] = True
        return _edge(text, out_path, cfg)


def _eleven(text, out_path, cfg):
    voice = _voice_cache.get("v") or cfg["models"]["elevenlabs_voice_id"]
    r = _post(voice, text, cfg)
    if r.status_code in (402, 404) and "v" not in _voice_cache:
        for alt in _account_voices():
            if alt == voice:
                continue
            r = _post(alt, text, cfg)
            if r.status_code < 400:
                print(f"Voice {voice} not allowed; using {alt}")
                voice = alt
                break
    if r.status_code >= 400:
        raise RuntimeError(f"ElevenLabs error {r.status_code}: {r.text[:300]}")
    _voice_cache["v"] = voice
    with open(out_path, "wb") as f:
        f.write(r.content)
    return out_path
