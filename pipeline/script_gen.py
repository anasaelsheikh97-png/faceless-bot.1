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
- Last line should invite a follow or comment, in one short sentence. Around the MIDDLE of the story, Pete also adds one
  very short friendly line (max 6 words) like "Follow so you don't miss tomorrow!" that does not interrupt the story.

Return ONLY JSON in this shape:
{{"topic": "short topic label",
 "title": "YouTube title under 80 chars",
 "description": "2 sentence description with 3 hashtags",
 "lines": [{{"text": "narration line", "keywords": "stock footage search"}}]}}"""


STORY_PROMPT = """You write the script of one episode of a daily animated Shorts series, set in a 3D toy-block town.
Series: "IN THIS TOWN". Every day the Mayor announces a NEW LAW and the whole town must follow it.
The town is always the same (town hall, square, fountain, houses, market) and the townspeople are always there.
Today: {niche}
Tone: {tone}
Language: {language}
Target spoken length: about {seconds} seconds (roughly {words} words total).

Episodes/laws already used (do NOT repeat or closely resemble):
{history}

Rules:
- THE LAW IS THE HOOK. Our best videos were weird, clear LAWS with a funny consequence: "Saying 'Stop' gets you jailed",
  "Whispering is illegal", "You must shout every truth". Write the law the same way: an ordinary thing that is now
  FORBIDDEN or COMPULSORY (talking, sneezing, saying a word, a colour, a door, a clock, a food) with a silly punishment or
  reward, understood by a child in 3 seconds. Not a plain exercise rule like "everyone must hop". The title MUST state the
  law and promise trouble, in the style "Saying 'Stop' Gets You Jailed - Today's Town Law" (max 70 chars, law first).
- Line 1 is said by the Mayor, MAX 9 words: "In this town, <the new law>!" The picture must SHOW what happens when the law is
  broken or obeyed, using one or two ACTIONS from this list: spin, highfive, hop, dance, backwards
  (walk backwards), freeze, wave, run, fall, clap, bow, march, jumpingjack, shiver, squat, sway. Example: "Sneezing means
  you must dance!" -> everyone sneezes, then dances. The Mayor, Mia and ALL the
  townspeople then really do it on screen.
- Line 2 must be a SURPRISE or a problem within 3 seconds (someone breaks the law right away), never a calm explanation.
- Every line where the town obeys the law carries "action": the action word(s) joined with "+", e.g.
  "spin+highfive". Use it on at least 6 lines (Mia and the Mayor obey too, the crowd does it with them).
  Lines of pure talking or arguing have no "action".
- The story then follows TODAY'S PLOT below and ends with a funny, surprising or warm resolution. The last line flows back
  into line 1 so it loops.
- Put the law in the top-level "law" field (max 9 words, no "In this town"), and short "rule" = "In this town, <law>".
- Cast: Pete (narrator), Mia (kid girl) and the Mayor are ALWAYS in the story. You may add 1 or 2 other
  characters (baker, police officer, grumpy neighbour...). The "characters" list only needs the EXTRA ones
  (Mia and the Mayor already have fixed looks, you may still give them a "holds" item).
- TODAY'S PLOT (this decides the whole story; follow it, do NOT fall back to "law, then everyone argues with the Mayor"):
  {plot}
  Keep it ONE clear problem, never a second law. Every episode must feel like a different little story with its own surprise.
- Each line has "crowd": "calm" (normal), "angry" or "cheer". Use "angry"/"cheer" only where the plot needs the town to react;
  do not use the same crowd pattern as other episodes.
- Write {lines} very short lines, 6 to 9 words each, one beat per line. Mix narration (Pete) and dialogue.
  "speaker" MUST be exactly Pete, Mia, Mayor or one of the extra character names (never "Everyone"/"Crowd").
- A line may add "prop" to hand the speaker an item. Allowed items (use ONLY these): umbrella, balloon, sword,
  phone, cake, key, book, ball, flower, pizza, hammer, trophy, icecream, sandwich, coin, crown, bucket, teddy, camera, guitar, fish.
- Plain spoken words only: no emojis, no stage directions, no speaker names inside the text.
- For each line give 2-3 English keywords and "scene": "town" = outside in the town (plaza, streets, the houses seen from outside).
  {inside_rule}

Look options for EXTRA characters (use ONLY these values):
 skin: light, tan, brown, dark | hair: brown, black, red, blonde, gray, blue, white, pink
 hair_style: spiky, cap, long, bun, bald, curly | shirt: red, blue, green, yellow, purple, orange, white, black, pink
 accessory: none, glasses, beard, hat | gender: m or f | age: kid, teen, adult, old

Return ONLY JSON in this shape:
{{"topic": "short episode label",
 "law": "everyone must walk backwards",
 "rule": "In this town, everyone must walk backwards",
 "title": "Law first, promise trouble, under 70 chars (e.g. Saying Stop Gets You Jailed - Today's Town Law)",
 "description": "2 sentence description with 3 hashtags",
 "characters": [{{"name": "Baker Bob", "gender": "m", "skin": "tan", "hair": "brown", "hair_style": "curly",
                  "shirt": "white", "accessory": "none", "age": "adult", "holds": "pizza"}}],
 "lines": [{{"speaker": "Mayor", "text": "In this town, everyone walks backwards!", "keywords": "mayor announcement",
             "scene": "town", "crowd": "calm"}},
            {{"speaker": "Mia", "text": "Okay, I am spinning!", "keywords": "girl spinning", "scene": "town",
             "crowd": "calm", "action": "spin"}}]}}"""

STORY_PROMPT_OPEN = """You write engaging mini-story scripts for faceless YouTube Shorts: a 3D toy-block animated
cartoon where the characters HOLD things and the story is about those things.
Story seed (inspiration only; ignore it if you have a better idea): {niche}
Tone: {tone}
Language: {language}
Target spoken length: about {seconds} seconds (roughly {words} words total).

Stories already used (do NOT repeat or closely resemble):
{history}

Rules:
- Do NOT use the "In this town" / Mayor / new-law format (that is a different series). Make a stand-alone story.
- ANY kind of story is allowed: funny, sweet, adventurous, mysterious, silly, inspiring. No required formula,
  no forced twist. It just has to be a clear, original story with a beginning, a problem and a satisfying ending.
- The story is about THINGS: an object is the star (a stubborn umbrella, a birthday cake, a lost key...).
  Every character holds something that matters to the story.
- The first 3 seconds decide everything: line 1 is a hook of MAX 6 words (a question or a strange
  situation) that makes people stay. No greetings, no slow intro. Start IN THE MIDDLE of the problem (the trouble has already
  started), never with a build-up or an explanation of who is who.
- Cast: 2 or 3 characters with different names and personalities, plus the narrator "Pete" who tells the story.
  Each character has a distinct look and a "holds" item.
- Write {lines} very short lines, 6 to 9 words each, one beat per line. Mix narration and dialogue.
  "speaker" MUST be exactly one of the character names or "Pete" (never "Everyone" or other labels).
- A line may add "prop" to hand the speaker a different item from that point on.
- Allowed items for "holds" / "prop" (use ONLY these): umbrella, balloon, sword, phone, cake, key, book, ball,
  flower, pizza, hammer, trophy, icecream, sandwich, coin, crown, bucket, teddy, camera, guitar, fish.
- Plain spoken words only: no emojis, no stage directions, no speaker names inside the text.
- For each line give 2-3 English stock-footage keywords AND a "scene": exactly one of classroom, courtroom,
  street, office, home, park, kitchen. Optional "action" per line (spin, highfive, hop, dance, freeze, wave, run, fall, clap, bow, march, jumpingjack, shiver, squat, sway) when everyone does something together. Keep the same scene for several lines and change it only when the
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
    "- Split the narration into {lines} very short lines, 6 to 9 words each, one idea per line (fast cuts).",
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


def _groq_call(model, prompt, strict=True):
    body = {"model": model, "temperature": 0.9, "max_tokens": 8000,
            "messages": [{"role": "user", "content": prompt}]}
    if "gpt-oss" in model:           # reasoning model: without this it can spend everything thinking and reply with nothing
        body["reasoning_effort"] = "low"
    if strict:                       # strict JSON mode sometimes rejects a long script: then we retry without it
        body["response_format"] = {"type": "json_object"}
    return requests.post(f"{GROQ_BASE}/chat/completions", headers=_groq_headers(), json=body, timeout=90)


def _groq_models():
    r = requests.get(f"{GROQ_BASE}/models", headers=_groq_headers(), timeout=30)
    r.raise_for_status()
    ids = [m["id"] for m in r.json().get("data", [])]
    good = [i for i in ids if ("llama" in i or "gpt-oss" in i or "qwen" in i)
            and not any(x in i for x in ("guard", "whisper", "tts", "playai", "distil", "vision", "prompt"))]
    return sorted(good, key=lambda i: ("versatile" not in i, i))


def _try_groq(model, prompt, tries):
    tries = max(tries, 3)
    strict = True
    for attempt in range(tries):
        try:
            r = _groq_call(model, prompt, strict)
        except requests.exceptions.RequestException as e:
            print(f"groq {model}: {type(e).__name__}, attempt {attempt + 1}/{tries}", flush=True)
            time.sleep(3)
            continue
        if r.status_code == 400 and "json_validate_failed" in r.text:
            print(f"groq {model}: bad JSON, retrying without strict mode ({attempt + 1}/{tries})", flush=True)
            strict = False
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
    order = [configured] + [m for m in _groq_models_safe() if m != configured][:4]
    for i, model in enumerate(order):
        if i:
            print(f"Trying Groq model {model}", flush=True)
        r = _try_groq(model, prompt, tries=2 if i else 3)
        if r is None:
            continue
        text = (r.json()["choices"][0]["message"].get("content") or "").strip()
        if text:
            return text
        print(f"groq {model}: empty reply", flush=True)      # try the next model
    raise RuntimeError("Groq did not answer (busy, unavailable or empty reply)")


def _groq_models_safe():
    try:
        return _groq_models()
    except Exception:
        return []


def _ask_anthropic(cfg, prompt):
    import anthropic
    msg = anthropic.Anthropic().messages.create(
        model=cfg["models"]["script_model"], max_tokens=6000,
        messages=[{"role": "user", "content": prompt}],
    )
    return msg.content[0].text


PLOTS = [
    "BACKFIRE: the law hurts the Mayor himself the most. He tries to cancel it but cannot until midnight, so Mia helps him survive it.",
    "LOOPHOLE: Mia finds a clever loophole in the exact words of the law and does the opposite while obeying it; the Mayor tries to close the loophole and fails.",
    "RIVALS: the baker and the police officer turn the law into a competition, the town picks sides, and the winner is a total surprise.",
    "MYSTERY: because of the law something goes missing; Mia follows funny clues; the culprit is the Mayor himself, by accident.",
    "KINDNESS: the law accidentally makes a lonely townsperson friends with everyone; warm ending; the Mayor steals the credit.",
    "VISITOR: a confused visitor arrives in the middle of the law and breaks it; the town tries to explain; the visitor ends up loving or ruining it.",
    "ESCALATION: each person adds one silly extra detail to the law until it is absurd; Mia stops everything with one simple sentence.",
    "EMERGENCY: a small emergency (a runaway cake, a rolling ball, sudden rain) happens and the law makes it hard; the town solves it by using the law in a creative way.",
    "KID MAYOR: Mia is Mayor for one minute and changes the law into something kind and fun; everyone loves it; the old Mayor gets jealous.",
    "CONTEST: the law starts a contest for a prize (trophy or crown); someone cheats or there is a tie; the winner is a surprising character.",
    "SECRET: someone is secretly breaking the law; Mia catches them; the reason is sweet (a surprise gift or party).",
    "VOTE: the town demands a vote on the law; counting the votes goes hilariously wrong; the law stays but changes in a funny way.",
]


LAW_IDEAS = ["a walking rule", "a talking rule", "a food rule", "a clothing rule", "a greeting rule",
             "a rule about hands and what people hold", "a rule about sounds and noise", "a rule about time",
             "a rule about animals", "a rule about colours", "a rule about doors and houses", "a rule about weather"]


def _inside_rule(cfg):
    """Most episodes visit the INSIDE of a town building so the town feels big and alive."""
    import random as _rr
    if not cfg.get("town_interiors", True) or _rr.random() > 0.7:
        return 'Every line uses "scene": "town" this episode.'
    place = _rr.choice([("home", "inside Mia's house (living room)"), ("kitchen", "inside the baker's kitchen"),
                        ("courtroom", "inside the Town Hall"), ("classroom", "inside the town school"),
                        ("office", "inside the Mayor's office")])
    return (f'IMPORTANT: for 3 or 4 lines IN A ROW in the middle of the story use "scene": "{place[0]}" '
            f'(the characters go {place[1]}); the first 3 and the last 2 lines stay "town". '
            f'A line right before going inside should say they are going in (e.g. "Let us go inside!") '
            f'and the line after coming back out should say so.')


def _pick_theme(history):
    import random
    return random.choice(LAW_IDEAS), "town"


OPEN_SEEDS = ["a stubborn umbrella", "a birthday cake nobody wants to cut", "a lost golden key", "a talking balloon",
              "a trophy that keeps changing hands", "a magic pizza", "a book that writes itself", "a very bouncy ball",
              "a flower that only blooms when someone is kind", "an ice cream that never melts",
              "a mysterious phone call", "a hammer that can fix anything but one thing", "a sandwich with a secret",
              "a lucky coin", "a toy sword duel", "a kid who finds a tiny door", "a robot learning to dance",
              "the worst day at school", "a dragon who is afraid of fire", "two friends and one last cookie"]


def generate_script(cfg, history):
    words = int(cfg["video"]["target_seconds"] * 2.5)
    style = cfg.get("style", "facts")
    template = {"story": STORY_PROMPT, "facts": FAST_FACTS_PROMPT}.get(style, FAST_FACTS_PROMPT)
    theme, scene = _pick_theme(history)
    niche = (f"Day {cfg.get('_day', 1)}. The Mayor's new law today (invent something fresh; idea type: {theme}). "
             f"Make it clearly DIFFERENT from earlier laws.")
    import random as _r
    _acts = ["spin", "highfive", "hop", "dance", "backwards", "freeze", "wave", "run", "fall", "clap", "bow",
             "march", "jumpingjack", "shiver", "squat", "sway"]
    _props = ["umbrella", "balloon", "sword", "phone", "cake", "key", "book", "ball", "flower", "pizza", "hammer", "trophy",
              "icecream", "sandwich", "coin", "crown", "bucket", "teddy", "camera", "guitar", "fish"]
    _recent = " ".join(history[-8:]).lower()
    _fresh = [p_ for p_ in _props if p_ not in _recent] or _props
    niche_extra = (f" FORCED VARIETY for this episode: the main law actions must be {_r.sample(_acts, 2)[0]} and/or {_r.sample(_acts, 2)[1]}"
                   f" (do NOT use spin or hop unless they are listed here); the star object is '{_r.choice(_fresh)}'; the second object is '{_r.choice(_fresh)}'.")
    niche += niche_extra
    if cfg.get("_format") == "open" and style == "story":      # the stand-alone stories (any idea except In This Town)
        import random
        template = STORY_PROMPT_OPEN
        niche = (f"{random.choice(OPEN_SEEDS)}. (Any other story idea is welcome too.)"
                 f" The star object must be '{random.choice(_fresh)}' and the main setting must be '{random.choice(['street', 'office', 'home', 'park', 'kitchen', 'classroom', 'courtroom'])}'.")
    prompt = template.format(
        niche=niche, tone=cfg["tone"], language=cfg["language"],
        seconds=cfg["video"]["target_seconds"], words=words,
        lines=cfg["video"].get("lines", 12),
        history="\n".join(f"- {h}" for h in history[-60:]) or "(none yet)",
        plot=__import__("random").choice(PLOTS),
        inside_rule=_inside_rule(cfg),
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
    want = int(cfg["video"].get("lines", 12))
    best = None
    for attempt in range(3):                      # the model often writes fewer lines than asked: ask again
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
            if attempt < 2:
                print("All providers failed; waiting 20 s and trying again", flush=True)
                time.sleep(20)
                continue
            raise RuntimeError("All AI providers failed: " + " | ".join(errors))
        match = re.search(r"\{.*\}", text, re.S)
        if not match:
            if attempt == 2 and best is None:
                raise RuntimeError(f"No JSON in model reply: {text[:200]}")
            continue
        try:
            data = json.loads(match.group(0))
        except Exception:
            continue
        if not data.get("lines"):
            continue
        if best is None or len(data["lines"]) > len(best["lines"]):
            best = data
        if len(best["lines"]) >= want - 1:
            break
        print(f"Only {len(best['lines'])} lines (wanted {want}); asking again", flush=True)
    assert best and best["lines"], "Script has no lines"
    data = best
    return data


def ask_llm(cfg, prompt):
    """Any text answer from the first provider that works (Groq -> Gemini -> Anthropic). Used by the long-form videos."""
    providers = []
    if os.environ.get("GROQ_API_KEY"):
        providers.append(("Groq", _ask_groq))
    if os.environ.get("GEMINI_API_KEY"):
        providers.append(("Gemini", _ask_gemini))
    if os.environ.get("ANTHROPIC_API_KEY"):
        providers.append(("Anthropic", _ask_anthropic))
    if not providers:
        raise RuntimeError("No AI key set.")
    errors = []
    for attempt in range(3):
        for name, ask in providers:
            try:
                text = ask(cfg, prompt)
                if text and text.strip():
                    return text
                errors.append(f"{name}: empty")
            except Exception as e:
                errors.append(f"{name}: {str(e)[:120]}")
                print(f"{name} failed: {str(e)[:160]}", flush=True)
        time.sleep(20)
    raise RuntimeError("All AI providers failed: " + " | ".join(errors[-4:]))
