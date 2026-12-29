"""Step 2: narration audio. Chain (order set by `voice_order` in config.yaml):
Kokoro (free, local, many voices) -> ElevenLabs -> Gemini TTS -> gTTS -> Edge TTS.
Once a provider fails (e.g. free-plan limits) the next one is used for the rest of the run."""
import base64
import os
import sys
import pathlib
import re
import subprocess
import time

import requests

_dead = set()
_fails = {}   # consecutive failures per provider; a provider is dropped only after 3 in a row


def _eleven(text, out_path, cfg, voice=None):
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


def _gemini(text, out_path, cfg, voice=None):
    model = cfg["models"].get("gemini_tts_model", "gemini-2.5-flash-preview-tts")
    voice = (voice or cfg["models"].get("gemini_voice", "Kore")).split("|")[0]
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
    style = cfg.get("tts_style")
    timeout = cfg.get("tts_timeout", 60)
    tries = cfg.get("tts_attempts", 2)
    if style:
        text = f"{style}\n\n{text}"
    body = {
        "contents": [{"parts": [{"text": text}]}],
        "generationConfig": {
            "responseModalities": ["AUDIO"],
            "speechConfig": {"voiceConfig": {"prebuiltVoiceConfig": {"voiceName": voice}}},
        },
    }
    last = None
    for attempt in range(tries):
        try:
            r = requests.post(url, headers={"x-goog-api-key": os.environ["GEMINI_API_KEY"]},
                              json=body, timeout=timeout)
        except requests.RequestException as e:      # timeouts etc: retry
            last = type(e).__name__
            time.sleep(3)
            continue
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


# our per-character voice names (Gemini names) -> Kokoro voices
KOKORO_MAP = {"Puck": "am_puck", "Charon": "am_onyx", "Fenrir": "am_fenrir", "Orus": "am_michael",
              "Iapetus": "bm_george", "Algenib": "am_adam", "Umbriel": "bm_daniel",
              "Kore": "af_kore", "Aoede": "af_aoede", "Leda": "bf_emma", "Zephyr": "af_sky",
              "Callirrhoe": "af_nova", "Autonoe": "bf_isabella"}
_kmodel = {}
_KREL = "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/"


def _kokoro_load():
    """kokoro-onnx (light, no spaCy/torch): downloads the model once into ~/.cache/kokoro."""
    if "k" in _kmodel:
        return _kmodel["k"]
    import urllib.request
    from kokoro_onnx import Kokoro
    d = os.path.expanduser("~/.cache/kokoro")
    os.makedirs(d, exist_ok=True)
    files = []
    for name in ("kokoro-v1.0.int8.onnx", "voices-v1.0.bin"):
        path = os.path.join(d, name)
        if not os.path.exists(path) or os.path.getsize(path) < 1_000_000:
            urllib.request.urlretrieve(_KREL + name, path)
        files.append(path)
    _kmodel["k"] = Kokoro(*files)
    return _kmodel["k"]


def _kokoro(text, out_path, cfg, voice=None):
    import soundfile as sf
    name, speed, pitch = (str(voice or "").split("|") + ["1.0", "1.0"])[:3]
    kv = KOKORO_MAP.get(name, "af_heart")
    k = _kokoro_load()
    samples, sr = k.create(text, voice=kv, speed=float(speed), lang="en-gb" if kv[0] == "b" else "en-us")
    wav = str(out_path) + ".wav"
    sf.write(wav, samples, sr)
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", wav, str(out_path)], check=True)
    os.remove(wav)
    _pitch(out_path, float(pitch))        # kids a bit higher, old people lower (same speed)


def _gtts(text, out_path, cfg, voice=None):
    from gtts import gTTS
    tlds = ["com", "co.uk", "com.au", "co.in", "ca", "ie"]
    tld = tlds[sum(map(ord, voice or "x")) % len(tlds)]  # different accent per character
    gTTS(text, lang=cfg.get("language_code", "en"), tld=tld).save(str(out_path))


_PIPER_URL = "https://huggingface.co/rhasspy/piper-voices/resolve/main/ar/ar_JO/kareem/medium/ar_JO-kareem-medium"


def _piper(text, out_path, cfg, voice=None):
    """Offline Arabic voice (Piper, ar_JO-kareem): runs on the runner, no quota. Model is downloaded once."""
    import requests
    model = pathlib.Path(cfg.get("piper_model", "/tmp/piper/ar_JO-kareem-medium.onnx"))
    if not model.exists():
        model.parent.mkdir(parents=True, exist_ok=True)
        for ext in (".onnx", ".onnx.json"):
            r = requests.get(_PIPER_URL + ext, timeout=300)
            r.raise_for_status()
            pathlib.Path(str(model).replace(".onnx", "") + ext).write_bytes(r.content)
    wav = str(out_path) + ".piper.wav"
    subprocess.run([sys.executable, "-m", "piper", "-m", str(model), "-f", wav, "--length-scale", "1.1"],
                   input=text.encode("utf-8"), check=True, capture_output=True, timeout=180)
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", wav, str(out_path)], check=True)
    os.remove(wav)


def _edge(text, out_path, cfg, voice=None):
    import asyncio
    import edge_tts
    v = cfg["models"].get("edge_voice", "en-US-AndrewNeural")

    async def run():
        await edge_tts.Communicate(text, v).save(str(out_path))
    asyncio.run(run())


def _pitch(path, factor):
    """Shift the voice up/down (keeps speed) so characters sound different even on fallbacks."""
    if abs(factor - 1.0) < 0.01:
        return
    sr = int(subprocess.run(
        ["ffprobe", "-v", "error", "-select_streams", "a:0", "-show_entries",
         "stream=sample_rate", "-of", "csv=p=0", str(path)],
        capture_output=True, text=True, check=True).stdout.strip() or 24000)
    tmp = str(path) + ".p.mp3"
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(path), "-af",
                    f"asetrate={int(sr * factor)},aresample=44100,atempo={1 / factor:.4f}", tmp],
                   check=True)
    os.replace(tmp, str(path))


def synthesize(text, out_path, cfg, voice=None, pitch=1.0):
    """voice: a Gemini voice name for this speaker; pitch: fallback voice shift (1.0 = none)."""
    providers = {"kokoro": (None, _kokoro), "elevenlabs": ("ELEVENLABS_API_KEY", _eleven),
                 "gemini": ("GEMINI_API_KEY", _gemini), "gtts": (None, _gtts), "edge": (None, _edge), "piper": (None, _piper)}
    order = cfg.get("voice_order") or ["kokoro", "elevenlabs", "gemini", "gtts", "edge"]
    chain = [(n, providers[n][0], providers[n][1]) for n in order if n in providers]
    errors = []
    for name, env, fn in chain:
        if name in _dead or (env and not os.environ.get(env)):
            continue
        try:
            fn(text, out_path, cfg, voice)
            if os.path.exists(out_path) and os.path.getsize(out_path) > 1000:
                _fails[name] = 0
                if name not in ("gemini", "kokoro"):      # these already have distinct voices
                    _pitch(out_path, pitch)
                return out_path
            raise RuntimeError("empty audio")
        except Exception as e:
            print(f"Voice provider {name} failed: {str(e)[:200]}")
            errors.append(name)
            _fails[name] = _fails.get(name, 0) + 1
            if name == "elevenlabs" or _fails[name] >= 3:   # ElevenLabs refusal is permanent on free plans
                _dead.add(name)
    raise RuntimeError("All voice providers failed: " + ", ".join(errors))


def synthesize_all(specs, cfg):
    """specs: list of (text, out_path, voice, pitch). Uses ONE provider for the whole video so a
    character never changes voice halfway: if a provider fails on any line, ALL lines are redone
    with the next provider. Returns the list of output paths."""
    order = cfg.get("voice_order") or ["kokoro", "elevenlabs", "gemini", "gtts", "edge"]
    providers = {"kokoro": (None, _kokoro), "elevenlabs": ("ELEVENLABS_API_KEY", _eleven),
                 "gemini": ("GEMINI_API_KEY", _gemini), "gtts": (None, _gtts), "edge": (None, _edge), "piper": (None, _piper)}
    errors = []
    for name in order:
        if name not in providers:
            continue
        env, fn = providers[name]
        if env and not os.environ.get(env):
            continue
        try:
            outs = []
            for text, out, voice, pitch in specs:
                for attempt in range(2):          # one retry per line, same provider
                    try:
                        fn(text, out, cfg, voice)
                        if not (os.path.exists(out) and os.path.getsize(out) > 1000):
                            raise RuntimeError("empty audio")
                        break
                    except Exception:
                        if attempt == 1:
                            raise
                        time.sleep(2)
                if name not in ("gemini", "kokoro"):
                    _pitch(out, pitch)
                outs.append(out)
            print(f"Voices: all {len(outs)} lines made with {name}", flush=True)
            return outs
        except Exception as e:
            print(f"Voice provider {name} failed ({str(e)[:160]}); redoing every line with the next one",
                  flush=True)
            errors.append(name)
    raise RuntimeError("All voice providers failed: " + ", ".join(errors))


def _silences(path, noise="-32dB", dur=0.3):
    """[(start, end)] of silent gaps in an audio file."""
    r = subprocess.run(["ffmpeg", "-hide_banner", "-i", str(path), "-af", f"silencedetect=n={noise}:d={dur}",
                        "-f", "null", "-"], capture_output=True, text=True)
    starts = [float(x) for x in re.findall(r"silence_start: ([\d.]+)", r.stderr)]
    ends = [float(x) for x in re.findall(r"silence_end: ([\d.]+)", r.stderr)]
    return list(zip(starts, ends[:len(starts)]))


def _split_group(audio, texts, outs):
    """Cut one narration made of len(texts) paragraphs into len(texts) files at its longest pauses.
    Returns False (nothing written) if the cut points look wrong."""
    n = len(texts)
    total = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of",
                                  "default=nw=1:nk=1", str(audio)], capture_output=True, text=True).stdout.strip())
    gaps = [g for g in _silences(audio) if 0.4 < g[0] < total - 0.4]
    if len(gaps) < n - 1:
        return False
    # the n-1 longest pauses are the paragraph breaks
    cuts = sorted(sorted(gaps, key=lambda g: g[1] - g[0], reverse=True)[:n - 1])
    bounds = [0.0] + [(a + b) / 2 for a, b in cuts] + [total]
    words = [max(1, len(t.split())) for t in texts]
    rate = total / sum(words)
    for k in range(n):
        seg = bounds[k + 1] - bounds[k]
        if not (0.4 * rate * words[k] <= seg <= 2.6 * rate * words[k] + 1.0):
            return False
    for k in range(n):
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(audio), "-ss", f"{bounds[k]:.3f}",
                        "-to", f"{bounds[k + 1]:.3f}", str(outs[k])], check=True)
    return True


def gemini_batched(specs, cfg, group=8):
    """Fewer Gemini calls (free quota is small): `group` paragraphs per request, cut apart at the pauses.
    A group that cannot be cut cleanly is voiced line by line. Raises if Gemini fails; the caller falls back."""
    voice = specs[0][2]
    for g in range(0, len(specs), group):
        part = specs[g:g + group]
        texts = [p[0] for p in part]
        outs = [p[1] for p in part]
        joined = tmp = str(outs[0]) + ".group.mp3"
        _gemini("\n\n".join(texts), joined, cfg, voice)
        ok = len(part) == 1 or _split_group(joined, texts, outs)
        if len(part) == 1:
            os.replace(joined, outs[0])
        elif not ok:
            print(f"Voice: group {g // group + 1} could not be cut, voicing it line by line", flush=True)
            for text, out, v, _ in part:
                _gemini(text, out, cfg, v)
        if os.path.exists(tmp):
            os.remove(tmp)
        time.sleep(cfg.get("tts_gap", 6))
    return [p[1] for p in specs]
