"""Creator skills: viral hooks + full video scripts (YouTube Shorts / long-form / Reels), shown on screen; saved only when the user asks."""
import re
import time
from pathlib import Path

from ..config import CFG
from ..core import tool, bus
from .files import known_folders

HOOK_GUIDE = """You are a top short-form video strategist. A hook is the first 1-3 seconds (spoken line + on-screen text
+ visual). Great hooks: open a curiosity gap, promise a specific payoff, create tension or a pattern interrupt,
call out the exact viewer, or state a bold/contrarian claim — in under 12 spoken words. Never clickbait that the
video can't pay off. Avoid generic openers ("In this video", "Hey guys", "Did you know" unless it is surprising).
Use proven frames: shocking number, "Stop doing X", "Nobody tells you…", POV, before/after, mistake reveal,
mini-story cold open, question with stakes, list tease ("3 things…"), challenge, myth-bust, secret/insider.
For each hook give: SPOKEN line, ON-SCREEN text (max 6 words), VISUAL for the first frame, the FRAME used,
and a 1-10 score with one-line reason. Rank best first. Write in the language requested (Hindi in Devanagari,
Hinglish in Roman script) and keep cultural context right: never insult or mock revered figures (gods, epic heroes, saints) — contrarian angles must stay respectful."""

SCRIPT_GUIDE = """You are an expert YouTube / Shorts scriptwriter who writes for retention.
Structure: 1) HOOK (0-3 s) with on-screen text, 2) setup that raises stakes fast, 3) value/story beats each with a
mini-cliffhanger or "open loop", 4) payoff that delivers the hook's promise, 5) short natural CTA.
Write it as a production script: for every beat give the timestamp, SPOKEN VO line, ON-SCREEN TEXT, and
VISUAL/B-ROLL idea. Keep sentences short and spoken-sounding. Match the requested length (≈2.5 words/second of
VO). End with: TITLE options (3), THUMBNAIL text (2 options), DESCRIPTION (2 lines) and 8 hashtags/tags.
Language as requested (Hindi in Devanagari, Hinglish in Roman). Myths/legends must be labelled as such."""


def _out_dir() -> Path:
    desk = known_folders().get("desktop")
    d = desk / "YouTube" / "OCEAN Scripts" if (desk / "YouTube").exists() else desk / "OCEAN Scripts"
    return d


def _save(kind, topic, text):
    """User rule: never write files on our own — only show + keep in RAM until they say 'save it'."""
    from .outputs import offer
    offer(kind, topic, text, _out_dir())
    return "not saved (say 'save it')"


def _write(system, prompt):
    from .computer import generate
    r = generate(prompt, CFG.get("code_model", CFG["text_model"]), fast=False, temperature=0.9,
                 system_instruction=system)
    return (r.text or "").strip()


@tool("Write scroll-stopping viral hooks (first 3 seconds) for a video/reel/short, scored and ranked, and save "
      "them to a file. Also use it to improve or rate a hook the user already has.",
      topic=("str", "Video topic / idea (or the existing hook to improve)"),
      platform=("str", "youtube_shorts / youtube_long / instagram_reels / tiktok", False,
                ["youtube_shorts", "youtube_long", "instagram_reels", "tiktok"]),
      language=("str", "Hindi / Hinglish / English", False),
      count=("int", "How many hooks (default 8)", False),
      audience=("str", "Who the video is for (optional)", False))
def write_viral_hooks(topic: str, platform: str = "youtube_shorts", language: str = "Hinglish", count: int = 8,
                      audience: str = ""):
    bus.emit("toast", text="Writing hooks…")
    text = _write(HOOK_GUIDE, f"Platform: {platform}\nLanguage: {language}\nAudience: {audience or 'general'}\n"
                              f"Topic / idea: {topic}\nWrite {count} hooks.")
    path = _save("hooks", topic, f"# Viral hooks — {topic}\n\n{text}\n")
    return {"saved": path, "hooks": text[:3500]}


@tool("Write a full ready-to-record video script (hook, beats with VO + on-screen text + visuals, payoff, CTA, "
      "titles, thumbnail text, tags) (shown on screen; saved only if asked).",
      topic=("str", "What the video is about"),
      kind=("str", "short (≤60 s) / long (minutes) / reel", False, ["short", "long", "reel"]),
      duration_seconds=("int", "Target length in seconds (default 45 for short, 480 for long)", False),
      language=("str", "Hindi / Hinglish / English", False),
      style=("str", "Tone/style, e.g. 'devotional storytelling', 'funny', 'documentary'", False),
      hook=("str", "Use this hook if the user picked one", False))
def write_video_script(topic: str, kind: str = "short", duration_seconds: int = 0, language: str = "Hinglish",
                       style: str = "", hook: str = ""):
    dur = duration_seconds or (480 if kind == "long" else 45)
    bus.emit("toast", text="Writing script…")
    text = _write(SCRIPT_GUIDE, f"Format: {kind}\nTarget length: {dur} seconds\nLanguage: {language}\n"
                                f"Style: {style or 'engaging, natural'}\nTopic: {topic}\n"
                                + (f"Use this exact hook: {hook}\n" if hook else ""))
    path = _save("script", topic, f"# Script — {topic}\n\n{text}\n")
    return {"saved": path, "script_preview": text[:3000],
            "note": "Shown on screen, NOT saved. Summarise briefly; offer to save it."}
