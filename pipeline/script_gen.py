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


def _gemini_call(model, prompt):
    return requests.post(
        f"{GEMINI_BASE}/models/{model}:generateContent",
        headers={"x-goog-api-key": os.environ["GEMINI_API_KEY"]},
        json={"contents": [{"parts": [{"text": prompt}]}],
              "generationConfig": {"responseMimeType": "application/json"}},
        timeout=120,
    )


def _pick_available_model():
    """Ask Google which models this key can use, and pick a normal 'flash' one."""
    r = requests.get(f"{GEMINI_BASE}/models", params={"pageSize": 200},
                     headers={"x-goog-api-key": os.environ["GEMINI_API_KEY"]}, timeout=60)
    r.raise_for_status()
    names = []
    for m in r.json().get("models", []):
        name = m["name"].split("/")[-1]
        if ("generateContent" in m.get("supportedGenerationMethods", [])
                and "flash" in name
                and not any(x in name for x in ("lite", "image", "tts", "live", "audio", "thinking", "exp"))):
            names.append(name)
    if not names:
        raise RuntimeError("No usable Gemini flash model found for this API key")
    return sorted(names)[-1]


def _call_with_retries(model, prompt, tries=4):
    """Retry on busy/overloaded replies (429, 5xx) with growing waits."""
    r = None
    for attempt in range(tries):
        r = _gemini_call(model, prompt)
        if r.status_code not in (429, 500, 502, 503, 504):
            return r
        wait = 10 * (attempt + 1)
        print(f"Gemini busy ({r.status_code}) on {model}, retrying in {wait}s", flush=True)
        time.sleep(wait)
    return r


def _ask_gemini(cfg, prompt):
    model = cfg["models"].get("gemini_model", "gemini-flash-latest")
    r = _call_with_retries(model, prompt)
    if r.status_code in (404, 429, 500, 502, 503, 504):
        # configured model gone or still overloaded: try a different current flash model
        alt = _pick_available_model()
        if alt != model:
            print(f"Switching Gemini model to {alt}", flush=True)
            r = _call_with_retries(alt, prompt)
    r.raise_for_status()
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
