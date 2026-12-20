"""Step 1: ask an LLM for a short video script as structured JSON.

Uses Gemini if GEMINI_API_KEY is set (free tier), otherwise Anthropic.
"""
import json
import os
import re
import time
import requests

PROMPT = """You write scripts for faceless YouTube Shorts.
Niche: {niche}
Tone: {tone}
Language: {language}
Target spoken length: about {seconds} seconds (roughly {words} words total).

Topics already covered (do NOT repeat or closely resemble):
{history}

Rules:
- Pick ONE specific, true, verifiable fact or story. No vague claims.
- First line must be a hook that makes people stay.
- Split the narration into 5-8 short lines, one idea per line.
- For each line give 1-2 English stock-footage search keywords that visually fit.
- Last line should invite a follow or comment, in one short sentence.

Return ONLY JSON in this shape:
{{"topic": "short topic label",
 "title": "YouTube title under 80 chars",
 "description": "2 sentence description with 3 hashtags",
 "lines": [{{"text": "narration line", "keywords": "stock footage search"}}]}}"""


GEMINI_BASE = "https://generativelanguage.googleapis.com/v1beta"
RETRY_CODES = (429, 500, 502, 503, 504)


def _headers():
    return {"x-goog-api-key": os.environ["GEMINI_API_KEY"]}


def _gemini_call(model, prompt):
    return requests.post(
        f"{GEMINI_BASE}/models/{model}:generateContent",
        headers=_headers(),
        json={"contents": [{"parts": [{"text": prompt}]}],
              "generationConfig": {"responseMimeType": "application/json"}},
        timeout=75,
    )


def _available_models():
    """Ask Google which models this key can use; newest 'flash' models first."""
    r = requests.get(f"{GEMINI_BASE}/models", params={"pageSize": 200},
                     headers=_headers(), timeout=60)
    r.raise_for_status()
    names = []
    for m in r.json().get("models", []):
        name = m["name"].split("/")[-1]
        if ("generateContent" in m.get("supportedGenerationMethods", [])
                and "flash" in name
                and not any(x in name for x in ("lite", "image", "tts", "live", "audio", "exp"))):
            names.append(name)
    return sorted(names, reverse=True)


def _try_model(model, prompt, tries):
    """Return a good response, or None if the model is missing, busy or too slow."""
    for attempt in range(tries):
        try:
            r = _gemini_call(model, prompt)
        except requests.exceptions.RequestException as e:  # timeouts, dropped connections
            print(f"{model}: {type(e).__name__}, attempt {attempt + 1}/{tries}", flush=True)
            time.sleep(5)
            continue
        if r.status_code == 404:
            print(f"{model}: not found", flush=True)
            return None
        if r.status_code in RETRY_CODES:
            print(f"{model}: busy ({r.status_code}), attempt {attempt + 1}/{tries}", flush=True)
            time.sleep(10 * (attempt + 1))
            continue
        r.raise_for_status()  # real errors (bad key, bad request) should stop here
        return r
    return None


def _ask_gemini(cfg, prompt):
    configured = cfg["models"].get("gemini_model", "gemini-flash-latest")
    r = _try_model(configured, prompt, tries=3)
    if r is None:
        for alt in _available_models()[:3]:
            if alt == configured:
                continue
            print(f"Trying Gemini model {alt}", flush=True)
            r = _try_model(alt, prompt, tries=2)
            if r is not None:
                break
    if r is None:
        raise RuntimeError("Gemini did not answer (busy or too slow). Run the workflow again in a few minutes.")
    return r.json()["candidates"][0]["content"]["parts"][0]["text"]


def _ask_anthropic(cfg, prompt):
    import anthropic
    msg = anthropic.Anthropic().messages.create(
        model=cfg["models"]["script_model"], max_tokens=1500,
        messages=[{"role": "user", "content": prompt}],
    )
    return msg.content[0].text


def generate_script(cfg, history):
    words = int(cfg["video"]["target_seconds"] * 2.5)
    prompt = PROMPT.format(
        niche=cfg["niche"], tone=cfg["tone"], language=cfg["language"],
        seconds=cfg["video"]["target_seconds"], words=words,
        history="\n".join(f"- {h}" for h in history[-60:]) or "(none yet)",
    )
    ask = _ask_gemini if os.environ.get("GEMINI_API_KEY") else _ask_anthropic
    text = ask(cfg, prompt)
    match = re.search(r"\{.*\}", text, re.S)
    if not match:
        raise RuntimeError(f"No JSON in model reply: {text[:200]}")
    data = json.loads(match.group(0))
    assert data["lines"], "Script has no lines"
    return data
