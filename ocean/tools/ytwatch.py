"""WATCH a YouTube video (Gemini sees the whole video: picture + sound) and work from it:
- analyze: hook, structure, pacing, visuals, why it works
- similar: an ORIGINAL script/content in the same format for the owner (never a copy)
- website: a professional single-file website inspired by the video's look / topic (glass effect, animations)
And ANALYZE a whole channel (public data) with a monetization check against YouTube Partner Program rules.
Free: uses the owner's Gemini key only."""
import re
import time
from pathlib import Path

from ..core import tool, log

OUT = Path.home() / "Documents" / "OCEAN"


def _video_part(url):
    from google.genai import types
    m = re.search(r"(?:v=|youtu\.be/|shorts/|live/)([\w-]{11})", url)
    if not m:
        raise ValueError("YouTube link samajh nahi aaya")
    return types.Part(file_data=types.FileData(file_uri=f"https://www.youtube.com/watch?v={m.group(1)}"))


def _ask(parts, **cfg):
    from .computer import generate
    last = None
    for i in range(4):
        try:
            return generate(parts, fast=False, **cfg).text or ""
        except Exception as e:
            last = e
            time.sleep(15 * (i + 1))
    raise RuntimeError(f"Gemini could not watch the video: {last}")


PROMPTS = {
    "analyze": """Watch this whole video carefully (picture AND sound). Give a creator's breakdown in Hinglish:
1. What it is about (2 lines) and who it is for.
2. HOOK: exact first 3 seconds (words + what is on screen) and why it stops the scroll.
3. STRUCTURE: beat-by-beat with timestamps (what is said, what is shown, cuts, text on screen, music/SFX).
4. STYLE: visual style, colours, fonts, editing pace (cuts per 10 s), voice tone, captions.
5. WHY IT WORKS (retention tricks) and what is weak.
6. How the owner can make a BETTER original video in this format (concrete steps). {extra}""",
    "similar": """Watch this whole video carefully (picture AND sound). Then write a NEW, ORIGINAL video for the owner in the
SAME FORMAT (same hook type, beat structure, pacing, length, style) but with fresh words and ideas — never copy its
lines, characters or branding. Give: 3 title options, the hook, the full script with [visual] notes per beat,
on-screen text, caption + hashtags, thumbnail idea. Owner's topic / channel: {extra}""",
    "website": """Watch this video carefully. Design a PROFESSIONAL website inspired by its topic, mood and visual style
(not a copy of any brand). Output ONE complete self-contained index.html (inline CSS + JS, no external files except
Google Fonts): modern layout, glassmorphism cards (backdrop-filter blur, soft borders), smooth scroll-reveal and
hover animations, gradient hero with headline, sections that tell the story, responsive for phone, accessible
contrast, real useful copy (no lorem ipsum). Owner's extra wishes: {extra}
Return ONLY the HTML.""",
}


@tool("WATCH a YouTube video yourself (you see and hear the whole video) and work from it: 'analyze' = full creator "
      "breakdown (hook, beats, style, why it works); 'similar' = write an ORIGINAL video in the same format for the "
      "owner; 'website' = build a professional website (glass effect, animations) inspired by it and open it. Use when "
      "the owner shares / mentions a YouTube link: 'ye video dekho', 'iske jaisa content banao', 'iske jaisi website'.",
      url=("str", "YouTube video / Short link"),
      task=("str", "analyze | similar | website", False, ["analyze", "similar", "website"]),
      extra=("str", "Owner's topic, channel or wishes (optional)", False))
def youtube_watch(url: str, task: str = "analyze", extra: str = ""):
    task = task if task in PROMPTS else "analyze"
    try:
        part = _video_part(url)
    except Exception as e:
        return {"error": str(e)}
    text = _ask([part, PROMPTS[task].format(extra=extra or "-")], temperature=0.5 if task != "analyze" else 0.3)
    if task == "website":
        html = re.sub(r"^```(?:html)?\s*|```\s*$", "", text.strip())
        if "<html" not in html.lower():
            return {"error": "website code incomplete, try again", "got": html[:300]}
        d = OUT / "websites" / time.strftime("site_%m%d_%H%M%S")
        d.mkdir(parents=True, exist_ok=True)
        f = d / "index.html"
        f.write_text(html, encoding="utf-8")
        try:
            import os
            os.startfile(str(f))
        except Exception:
            pass
        return {"website": str(f), "note": "Opened in the browser. To improve it, use coding mode on this folder."}
    from .outputs import offer
    offer("youtube_watch", f"{task} {url}"[:60], text, OUT / "video notes")
    return {"task": task, "result": text[:7000]}


YPP = """YouTube Partner Program (2026 rules):
- Full monetization (ad revenue): 1,000 subscribers AND (4,000 valid public watch hours in last 12 months OR 10 million
  public Shorts views in last 90 days).
- Early tier (fan funding: memberships, Super Thanks, Shopping): 500 subscribers + 3 public uploads in 90 days AND
  (3,000 watch hours in 12 months OR 3 million Shorts views in 90 days).
- Also: follow monetization policies (original content, no reused/repetitive mass content, 2-step verification,
  AdSense linked, no active Community Guidelines strikes)."""


@tool("ANALYZE a YouTube channel (any channel or the owner's own): niche, upload rhythm, best/worst videos, what to "
      "copy or fix, growth plan, and a MONETIZATION check against YouTube Partner Program rules (how far from 1,000 "
      "subs / 4,000 hours / 10M Shorts views). Give a handle like @name or a channel link.",
      channel=("str", "Handle (@name) or channel link"),
      goal=("str", "What the owner wants (e.g. 'monetize fast', 'beat this competitor')", False))
def youtube_channel_analyze(channel: str, goal: str = ""):
    from .daily import youtube_report
    own, data, ch = "", None, ""
    try:
        # owner's OWN channels ('mera channel' or a key from youtube_channels.json): use the connected YouTube API,
        # never guess a handle - a guessed '@name' is someone else's / a 404
        from .youtube import ALIASES, KEYS, youtube_my_channel, youtube_analytics
        c = (channel or "").strip().lower().lstrip("@")
        ch = ALIASES.get(c) or next((v for a, v in ALIASES.items() if a in c), "")
        if not ch and c in ("", "my", "mine", "mera", "mera channel", "my channel"):
            ch = KEYS[0]                               # first connected channel
        if ch:
            mine = (youtube_my_channel(ch, 15) or {}).get(ch, {})
            if mine and not mine.get("error"):
                data = {"channel": mine.get("channel"), "handle": mine.get("handle"),
                        "subscribers": mine.get("subscribers"), "total_views": mine.get("total_views"),
                        "video_count": mine.get("videos"), "videos": mine.get("latest")}
            try:
                own = str(youtube_analytics(ch))[:3000]
            except Exception:
                pass
            if data is None and mine.get("handle"):
                data = youtube_report(mine["handle"])
    except Exception:
        log.exception("own channel lookup")
    if data is None:
        data = youtube_report(channel)
    if data.get("error"):
        return data
    import json
    prompt = f"""You are a senior YouTube growth strategist. Analyse this channel from its public data.
{YPP}
CHANNEL DATA: {json.dumps(data, ensure_ascii=False)}
{('OWNER ANALYTICS: ' + own) if own else ''}
Owner's goal: {goal or 'grow and monetize'}
Answer in Hinglish, sections: 1) Niche & audience 2) Upload rhythm & formats 3) What works (top videos, why)
4) What's weak 5) MONETIZATION STATUS — subs vs 1,000 / 500, and what is unknown from public data (watch hours,
Shorts views in 90 days) with an honest estimate 6) 30-day action plan (exact video ideas + schedule)
7) Risks (reused content, policy). Be concrete, no fluff."""
    try:                                              # the owner's yt-audit skill = the playbook for this job
        from .creative import _skills
        sk = _skills().get("yt-audit")
        if sk:
            prompt = ("Follow this YouTube audit playbook where it fits the data you have:\n"
                      + sk.read_text(encoding="utf-8", errors="ignore")[:14000] + "\n\n" + prompt)
    except Exception:
        pass
    text = _ask([prompt], temperature=0.4)
    return {"channel": data.get("channel"), "subscribers": data.get("subscribers"), "analysis": text[:7000]}
