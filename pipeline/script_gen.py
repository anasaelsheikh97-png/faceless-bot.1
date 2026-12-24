"""Step 1: ask an LLM for a short video script as structured JSON.

Tries Groq (GROQ_API_KEY), then Gemini (GEMINI_API_KEY), then Anthropic (ANTHROPIC_API_KEY),
whichever keys are set, and moves to the next one if a provider fails.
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


STORY_PROMPT = """You write engaging mini-story scripts for faceless YouTube Shorts: a 3D toy-block animated
cartoon where the characters HOLD things and the story is about those things.
Story seed (inspiration only; ignore it if you have a better idea): {niche}
Tone: {tone}
Language: {language}
Target spoken length: about {seconds} seconds (roughly {words} words total).

Stories already used (do NOT repeat or closely resemble):
{history}

Rules:
- ANY kind of story is allowed: funny, sweet, adventurous, mysterious, silly, inspiring. No required formula,
  no forced twist. It just has to be a clear, original story with a beginning, a problem and a satisfying ending.
- The story is about THINGS: an object is the star (a stubborn umbrella, a birthday cake, a lost key...).
  Every character holds something that matters to the story.
- The first 3 seconds decide everything: line 1 is a hook of MAX 6 words (a question or a strange
  situation) said by a CHARACTER (not Pete) who is holding the star object. No greetings, no slow intro.
- The video must LOOP: the last line flows back into line 1 (echo its words or finish its thought), so when
  the Short restarts it feels like one continuous story.
- Recurring series: the main character is ALWAYS Mia (a kid girl, gender f, age kid, skin tan, hair black,
  hair_style long, shirt purple). Keep that exact look. Add 1 or 2 other characters that fit today's story.
- Cast: 2 or 3 characters with different names and personalities, plus the narrator "Pete" who tells the story.
  Each character has a distinct look and a "holds" item.
- Write {lines} very short lines, MAX 9 words each, one beat per line. Mix narration and dialogue.
  "speaker" MUST be exactly one of the character names or "Pete" (never "Everyone" or other labels).
- A line may add "prop" to hand the speaker a different item from that point on.
- Allowed items for "holds" / "prop" (use ONLY these): umbrella, balloon, sword, phone, cake, key, book, ball,
  flower, pizza, hammer, trophy, icecream, sandwich, coin.
- Plain spoken words only: no emojis, no stage directions, no speaker names inside the text.
- For each line give 2-3 English stock-footage keywords AND a "scene": exactly one of classroom, courtroom,
  street, office, home, park, kitchen. Keep the same scene for several lines and change it only when the
  story moves to a new place.
- The last line ends the story naturally (a warm, funny or surprising ending, your choice).

Look options (use ONLY these values):
 skin: light, tan, brown, dark | hair: brown, black, red, blonde, gray, blue, white, pink
 hair_style: spiky, cap, long, bun, bald, curly | shirt: red, blue, green, yellow, purple, orange, white, black, pink
 accessory: none, glasses, beard, hat | gender: m or f | age: kid, teen, adult, old
(the voice is chosen from gender + age)

Return ONLY JSON in this shape:
{{"topic": "short story label",
 "title": "YouTube title under 80 chars that makes people curious",
 "description": "2 sentence description with 3 hashtags",
 "characters": [{{"name": "Mia", "gender": "f", "skin": "tan", "hair": "black", "hair_style": "long",
                  "shirt": "purple", "accessory": "none", "age": "kid", "holds": "umbrella"}}],
 "lines": [{{"speaker": "Mia", "text": "spoken line", "keywords": "stock footage search",
             "scene": "park"}}]}}"""

FAST_FACTS_PROMPT = PROMPT.replace(
    "- Split the narration into 5-8 short lines, one idea per line.",
    "- Split the narration into {lines} very short lines, MAX 9 words each, one idea per line (fast cuts).",
).replace("- Last line should invite", "- Add a surprising twist near the end.\n- Last line should invite")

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


GROQ_BASE = "https://api.groq.com/openai/v1"


def _groq_headers():
    return {"Authorization": "Bearer " + os.environ["GROQ_API_KEY"]}


def _groq_call(model, prompt):
    return requests.post(
        f"{GROQ_BASE}/chat/completions", headers=_groq_headers(),
        json={"model": model, "temperature": 0.9,
              "response_format": {"type": "json_object"},
              "messages": [{"role": "user", "content": prompt}]},
        timeout=60,
    )


def _groq_models():
    r = requests.get(f"{GROQ_BASE}/models", headers=_groq_headers(), timeout=30)
    r.raise_for_status()
    ids = [m["id"] for m in r.json().get("data", [])]
    good = [i for i in ids if ("llama" in i or "gpt-oss" in i or "qwen" in i)
            and not any(x in i for x in ("guard", "whisper", "tts", "playai", "distil", "vision", "prompt"))]
    return sorted(good, key=lambda i: ("versatile" not in i, i))


def _try_groq(model, prompt, tries):
    for attempt in range(tries):
        try:
            r = _groq_call(model, prompt)
        except requests.exceptions.RequestException as e:
            print(f"groq {model}: {type(e).__name__}, attempt {attempt + 1}/{tries}", flush=True)
            time.sleep(3)
            continue
        if r.status_code in (404, 400) and ("model" in r.text.lower()):
            print(f"groq {model}: unavailable ({r.status_code})", flush=True)
            return None
        if r.status_code in RETRY_CODES:
            print(f"groq {model}: busy ({r.status_code}), attempt {attempt + 1}/{tries}", flush=True)
            time.sleep(5 * (attempt + 1))
            continue
        if r.status_code >= 400:
            raise RuntimeError(f"Groq error {r.status_code}: {r.text[:300]}")
        return r
    return None


def _ask_groq(cfg, prompt):
    configured = cfg["models"].get("groq_model", "llama-3.3-70b-versatile")
    r = _try_groq(configured, prompt, tries=3)
    if r is None:
        for alt in _groq_models()[:3]:
            if alt == configured:
                continue
            print(f"Trying Groq model {alt}", flush=True)
            r = _try_groq(alt, prompt, tries=2)
            if r is not None:
                break
    if r is None:
        raise RuntimeError("Groq did not answer (busy or model unavailable)")
    return r.json()["choices"][0]["message"]["content"]


def _ask_anthropic(cfg, prompt):
    import anthropic
    msg = anthropic.Anthropic().messages.create(
        model=cfg["models"]["script_model"], max_tokens=1500,
        messages=[{"role": "user", "content": prompt}],
    )
    return msg.content[0].text


SEEDS = ["a stubborn umbrella", "a birthday cake nobody wants to cut", "a lost golden key", "a talking balloon",
         "a trophy that keeps changing hands", "a magic pizza", "a book that writes itself", "a very bouncy ball",
         "a flower that only blooms when someone is kind", "an ice cream that never melts",
         "a mysterious phone call", "a hammer that can fix anything but one thing", "a sandwich with a secret",
         "a lucky coin", "a toy sword duel"]


def _pick_theme(history):
    import random
    return random.choice(SEEDS), "park"


def generate_script(cfg, history):
    words = int(cfg["video"]["target_seconds"] * 2.5)
    style = cfg.get("style", "facts")
    template = {"story": STORY_PROMPT, "facts": FAST_FACTS_PROMPT}.get(style, FAST_FACTS_PROMPT)
    theme, scene = _pick_theme(history)
    niche = (f"{theme}. (Any other story is welcome too.) Make it clearly DIFFERENT from the stories "
             f"already used. General flavour: {cfg['niche']}")
    prompt = template.format(
        niche=niche, tone=cfg["tone"], language=cfg["language"],
        seconds=cfg["video"]["target_seconds"], words=words,
        lines=cfg["video"].get("lines", 12),
        history="\n".join(f"- {h}" for h in history[-60:]) or "(none yet)",
    )
    providers = []
    if os.environ.get("GROQ_API_KEY"):
        providers.append(("Groq", _ask_groq))
    if os.environ.get("GEMINI_API_KEY"):
        providers.append(("Gemini", _ask_gemini))
    if os.environ.get("ANTHROPIC_API_KEY"):
        providers.append(("Anthropic", _ask_anthropic))
    if not providers:
        raise RuntimeError("No AI key set. Add GROQ_API_KEY (or GEMINI_API_KEY / ANTHROPIC_API_KEY).")
    text, errors = None, []
    for name, ask in providers:
        try:
            text = ask(cfg, prompt)
            print(f"Script written by {name}", flush=True)
            break
        except Exception as e:  # move on to the next provider
            errors.append(f"{name}: {e}")
            print(f"{name} failed: {e}", flush=True)
    if text is None:
        raise RuntimeError("All AI providers failed: " + " | ".join(errors))
    match = re.search(r"\{.*\}", text, re.S)
    if not match:
        raise RuntimeError(f"No JSON in model reply: {text[:200]}")
    data = json.loads(match.group(0))
    assert data["lines"], "Script has no lines"
    return data
