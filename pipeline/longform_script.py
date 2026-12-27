"""Weekly long video: writes an Arabic narration (simple Fusha) for one story from long_stories.py.
Three calls (opening / middle / ending) keep every answer short enough for the free models, then one review
call removes anything that is not in the sources."""
import json
import re
import unicodedata

from pipeline.script_gen import ask_llm

SCENE_TYPES = ["desert_day", "desert_sunset", "desert_night", "oasis", "mountain", "sea_day", "sea_storm", "ship",
               "cave", "city", "palace", "garden", "well", "stars"]

RULES = """You are a kind teacher explaining {kind_note} to ordinary people, including
children and people who know nothing about the story. The video is calm, warm and respectful. Write in VERY SIMPLE
Arabic: everyday words, short sentences (at most 12 words each), no rare or literary words, no diacritics.

MAKE IT EASY TO FOLLOW (most important)
- {structure}
- Explain every person the first time you mention him in one easy phrase (for example "يعقوب عليه السلام، وهو والد يوسف").
- Use at most 4 names in the whole story. Do not use hard names, tribes, or long lists of places and numbers.
- From the KEY FACTS choose only the 7 or 8 MAIN events that make the story clear and skip all other details.
- Say the main idea in different simple words more than once, like a teacher speaking to a child.
- Finish with ONE simple lesson (at most two), explained in plain words.

GROWTH RULES (what makes people stay and share)
- Name the viewer: scene 1 speaks to a clear person ("هل تشعر أن..."، "يا من..."), a real situation they know.
- Best part first: scene 1 gives the most interesting point or the answer's promise, then the rest explains it.
- Cut the drag: every scene adds something new; no repeating the same idea, no long greetings, no filler.
- Make it sendable: end with one short sentence that a viewer would want to send to a friend or family member.

STRICT RULES
1. Use ONLY the events in the SOURCES and KEY FACTS below. Do not add names, numbers, dialogue, places, miracles or any
   detail that is not in them (no Israelite tales, no invented conversations). If you are not sure, leave it out.
2. Never quote the text of a Quran verse or a hadith (you may misquote). Retell the meaning in your own simple words.
3. After a prophet's name always say "عليه السلام" (for Muhammad say "صلى الله عليه وسلم" in full words, never a symbol).
   After a companion's name say "رضي الله عنه". Write "الله" with respect, no jokes, no dramatic exaggeration.
4. The pictures will show only landscapes, places and objects: NEVER describe what a prophet, a companion or an angel
   looks like (face, body, clothes). Narrate the events and the lessons.
5. Spoken style: each scene is {words} words (never fewer than 18), two or three short complete sentences, no lists, no
   brackets, no emojis, no Latin letters, numbers written as words.
6. Warm, human tone, as if talking to a child sitting beside you. Ask a simple question now and then.

SCENE TYPES you may choose for the picture of each scene (use the one that fits the place and time of the event,
and vary them): {scene_types}
"""

PART1 = RULES + """
STORY: {title}
SOURCES: {sources}
KEY FACTS: {facts}

Write PART 1 of 3: exactly {n} scenes. Scene 1 is a gripping hook (a question or a surprising fact from the story,
without spoiling the ending) and scene 2 welcomes the viewer and names the story. Then the background and the first events.
Return ONLY JSON:
{{"title": "an attractive Arabic YouTube title under 80 characters that includes the story name",
 "description": "2 short Arabic sentences for the video description",
 "scenes": [{{"text": "...", "scene": "desert_day", "chapter": "short Arabic chapter title (only on scene 1 and when a new part of the story starts)"}}]}}
Scene 1 MUST have a chapter (use "المقدمة")."""

PART2 = RULES + """
STORY: {title}
SOURCES: {sources}
KEY FACTS: {facts}

The previous scenes ended with: {tail}

Write PART 2 of 3: exactly {n} scenes that continue the events (do not repeat anything). About halfway through, add one short scene that says warmly: if the video is helping you, subscribe and send it to someone who needs it, then continue. Put a "chapter" title on the scene
where a new stage of the story starts. Return ONLY JSON:
{{"scenes": [{{"text": "...", "scene": "sea_day", "chapter": "optional"}}]}}"""

PART3 = RULES + """
STORY: {title}
SOURCES: {sources}
KEY FACTS: {facts}

The previous scenes ended with: {tail}

Write PART 3 of 3: exactly {n} scenes. Finish the events, then 3 or 4 scenes of lessons we learn from the story (only lessons
that clearly follow from it), then the final scenes: ask the viewer one question to answer in the comments, invite them
to like and subscribe, and end with a short supplication or a kind farewell ("وإلى لقاء قريب إن شاء الله"). Add a "chapter"
"الدروس المستفادة" on the first lesson scene. Return ONLY JSON:
{{"scenes": [{{"text": "...", "scene": "stars", "chapter": "optional"}}]}}"""

REVIEW = """You are a careful Islamic-content reviewer. Below is a narration script for the story "{title}" and the ONLY
sources it may rely on.
SOURCES: {sources}
KEY FACTS: {facts}

SCRIPT (numbered scenes):
{script}

Find scenes that (a) state any event, number, name, dialogue or detail that is NOT in the sources/key facts,
(b) quote verse or hadith wording, (c) describe the looks of a prophet, companion or angel, (d) lack the proper
"عليه السلام" after a prophet's name, or (e) are disrespectful in tone. For each such scene give a corrected text of the
same length that keeps only what is supported. If everything is fine return an empty list.
Return ONLY JSON: {{"fixes": [{{"i": 12, "text": "corrected Arabic text"}}]}}"""


def _json(text):
    m = re.search(r"\{.*\}", text, re.S)
    if not m:
        raise ValueError("no JSON")
    return json.loads(m.group(0))


def _clean(t):
    t = str(t).replace("ﷺ", "صلى الله عليه وسلم").replace("ﷻ", "")
    t = re.sub(r"[A-Za-z]+", "", t)                         # no Latin letters (the voice would read them badly)
    t = re.sub(r"[\U00010000-\U0010ffff\u2600-\u27bf]", "", t)
    t = "".join(ch for ch in t if unicodedata.category(ch) not in ("Cf", "Cc", "Co", "Cs") or ch in " ")
    t = re.sub(r"\s+", " ", t).strip()
    return t


def _ask_json(cfg, prompt, need_scenes=True, tries=3):
    last = None
    for _ in range(tries):
        try:
            data = _json(ask_llm(cfg, prompt))
            if need_scenes and not data.get("scenes"):
                raise ValueError("no scenes")
            return data
        except Exception as e:
            last = e
            print(f"Long script: bad answer ({str(e)[:80]}), asking again", flush=True)
    raise RuntimeError(f"Long script failed: {last}")


def _scenes(items, fallback_types):
    out = []
    for k, s in enumerate(items):
        if not isinstance(s, dict):
            continue
        text = _clean(s.get("text", ""))
        if len(text.split()) < 5:
            continue
        st = str(s.get("scene", "")).strip().lower()
        if st not in SCENE_TYPES:
            st = fallback_types[k % len(fallback_types)]
        out.append({"text": text, "scene": st, "chapter": _clean(s.get("chapter", "")) or None})
    return out


def _kind(story):
    if story.get("kind") == "topic":
        return {"kind_note": "a useful real-life topic and what Islam teaches about it, from the Quran and the authentic Sunnah",
                "structure": ("Explain the topic as clear steps: start with a real situation people face today that everyone knows, then what Islam "
                              "teaches about it (only from the KEY FACTS), then a short example from the life of the prophets or a hadith story if "
                              "it is in the KEY FACTS, then 3 simple practical solutions the viewer can do today. Give general guidance only, "
                              "never issue religious rulings (fatwas), and say once that for personal questions we ask a trusted scholar.")}
    return {"kind_note": "a true story from the Quran and the authentic Sunnah",
            "structure": "Tell it as one simple story: who is it about, what happened first, what happened next, how it ended, what we learn."}


def write_script(cfg, story):
    lc = cfg.get("long", {})
    n = int(lc.get("scenes_per_part", 16))
    words = lc.get("words_per_scene", "22 to 30")
    facts = "؛ ".join(story["facts"])
    base = dict(title=story["title"], sources=story["sources"], facts=facts, n=n, words=words,
                scene_types=", ".join(SCENE_TYPES), **_kind(story))
    fb = ["desert_day", "mountain", "sea_day", "garden", "city", "stars"]
    p1 = _ask_json(cfg, PART1.format(**base))
    scenes = _scenes(p1["scenes"], fb)
    title = _clean(p1.get("title", "")) or story["title"]
    description = _clean(p1.get("description", ""))
    for part in (PART2, PART3):
        tail = " ".join(s["text"] for s in scenes[-3:])
        p = _ask_json(cfg, part.format(tail=tail, **base))
        scenes += _scenes(p["scenes"], fb)
    # review pass: remove anything not in the sources
    try:
        numbered = "\n".join(f"{i}: {s['text']}" for i, s in enumerate(scenes))
        rv = _ask_json(cfg, REVIEW.format(title=story["title"], sources=story["sources"], facts=facts,
                                          script=numbered), need_scenes=False, tries=2)
        fixed = 0
        for fx in rv.get("fixes", []):
            i, t = fx.get("i"), _clean(fx.get("text", ""))
            if isinstance(i, int) and 0 <= i < len(scenes) and len(t.split()) >= 5:
                scenes[i]["text"] = t
                fixed += 1
        print(f"Review pass: {fixed} scene(s) corrected", flush=True)
    except Exception as e:
        print(f"Review pass skipped: {str(e)[:100]}", flush=True)
    if scenes:
        scenes[0]["chapter"] = scenes[0].get("chapter") or "المقدمة"
    words_total = sum(len(s["text"].split()) for s in scenes)
    print(f"Long script: {len(scenes)} scenes, {words_total} words", flush=True)
    return {"title": title[:95], "description": description, "scenes": scenes,
            "story": story["id"], "sources": story["sources"]}
