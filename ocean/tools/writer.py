"""OCEAN's writer brain: long, well-structured writing (emails, letters, reports, guides, PDFs/Word documents) done by
Gemini's text model with a professional writing guide and an exact length target — the voice model only talks, so
it hands any real writing job to this. Output is light markdown that the email and document makers turn into a
designed / decorative layout (headings, emoji, bullets, tables, highlight boxes)."""
import re

from ..core import tool, log

WORDS_PER_PAGE = 450

GUIDE = """You are OCEAN's writer — an expert human writer and designer of emails and documents.
Write the requested piece COMPLETELY, in light markdown that will be rendered into a beautiful layout.

FORMAT RULES (follow exactly):
- Section headings: "## <one fitting emoji> Heading"  (sub-headings "### ...").
- Bullets "- " with **bold** key words; numbered steps "1. ".
- Whenever you list items/prices/dates/features/status/comparisons, use a markdown table:
  | Column A | Column B |
  |---|---|
  | value | value |
- Highlight boxes: a line starting with "> " (use 1-3 for key takeaways / important notes).
- Section dividers: a line "---" between big parts.
- No HTML, no code fences, no title line at the very top (the title is shown separately).

STYLE:
- simple: formal, crisp, very few emojis.  designed: friendly-professional, a few emojis.
- decorative and festive styles (birthday, diwali, holi, wedding, candy, rainbow…): warm, celebratory, rich emojis.
- corporate / slate / sapphire / silver / mono / newspaper: professional, few emojis.
- other styles: match their mood (e.g. galaxy/neon/startup = futuristic, rose/lotus = gentle, royal/gold = grand).

TRUTH (most important):
- NEVER invent facts, numbers, specs, features, prices, names or claims (no made-up encryption standards,
  speeds, platforms, statistics). Use only facts from the brief and the fact sheet below. If a detail is not
  given, describe it in general words instead of inventing it.

QUALITY:
- Specific, concrete, useful content — real details, examples, numbers where sensible. No filler, no repetition.
- Natural human tone. Match the language asked (Hindi in Devanagari, Hinglish, or English).
- For an EMAIL: start with a greeting line, a warm opening, then the sections, a closing line, and a sign-off
  ("Warm regards,\\n<sender>").
- LENGTH IS MANDATORY: write about {words} words ({pages}). Long pieces need many sections, sub-sections,
  tables and examples to reach the length — do not stop early."""


OCEAN_FACTS = """OCEAN facts (true, use when writing about OCEAN itself):
- Personal AI assistant for a Windows laptop, open source. Female persona. Free: Google Gemini API (cloud) +
  free/open-source tools; an offline small model (Ollama) only as a fallback.
- Voice talk in Hindi/English (Gemini Live), Holo HUD desktop UI, always-listening voice.
- Laptop control: apps, YouTube songs, play/pause/next, volume/brightness, clicking links/buttons by name,
  screenshots, screen recording, file search, sort Downloads, laptop health check.
- WhatsApp Desktop: send (asks first), read unread chats, read a chat, Status. Instagram DMs via the browser.
- Gmail (read, search, reply, archive, designed/decorative HTML emails with attachments) and Google Drive
  (find, upload, download, share) through the owner's Google account.
- Makes Excel / PDF / Word documents; research on the web; study notes/quizzes/flashcards; maths solving;
  3D hologram models from words/photos/sketches; coding mode and self-upgrade of her own code; YouTube helpers.
- Android phone app (OCEAN app) with fingerprint unlock; works on the same Wi-Fi or from anywhere through a free
  Cloudflare tunnel; 6-digit pairing PIN with lockout. Laptop has Face unlock + PIN lock.
- Safety: asks before sending, deleting, sharing or paying; never types passwords; keeps mail/chat contents out
  of her logs; data such as settings and memories stay in a local folder on the laptop (AI replies come from
  Google's Gemini cloud)."""


def write(kind="email", brief="", pages=1.0, style="designed", language="English", sender="", to=""):
    from ..config import CFG
    sender = sender or CFG.get("owner_name") or "OCEAN"
    from .computer import generate
    pages = max(0.3, float(pages or 1))
    words = int(pages * WORDS_PER_PAGE)
    facts = ("\n\n" + OCEAN_FACTS) if "ocean" in (brief or "").lower() else ""
    prompt = (GUIDE.format(words=words, pages=f"{pages:g} page(s)") + facts +
              f"\n\nWRITE THIS {kind.upper()} now.\nStyle: {style}. Language: {language}. Sender: {sender}."
              + (f" Recipient: {to}." if to else "") + f"\nBrief from the owner:\n{brief}\n")
    text = ""
    for attempt in range(2):
        r = generate(prompt, fast=False, max_output_tokens=min(32000, words * 4 + 2000), temperature=0.7)
        text = (r.text or "").strip()
        text = re.sub(r"^```(?:markdown)?\s*|\s*```$", "", text)
        n = len(re.findall(r"\w+", text))
        if n >= words * 0.8 or attempt:
            break
        log.info("writer: %d/%d words, extending", n, words)        # too short: ask to continue / expand
        prompt += (f"\n\nYour previous draft had only {n} words; the target is {words}. Write the FULL piece again, "
                   "much more detailed (more sections, examples and tables), reaching the target length.")
    return text


def write_table(brief, rows=0, language="English"):
    """A full data table (markdown) for Excel: header + many real rows. rows=0 -> read the number from the brief."""
    from .computer import generate
    m = re.search(r"(\d{1,3})\s*\+?\s*(?:features?|rows?|items?|points?|entries|things|ideas|names|products|days?)",
                  brief or "", re.I)
    n = rows or (int(m.group(1)) if m else 20)
    n = max(5, min(n, 200))
    facts = ("\n\n" + OCEAN_FACTS) if "ocean" in (brief or "").lower() else ""
    prompt = (f"Make a complete spreadsheet table for this request:\n{brief}\n\n"
              f"Return ONLY a markdown table: one header row, then a |---| row, then AT LEAST {n} data rows. "
              "Pick 4-7 useful columns (e.g. No., Name, Category, Description, Example, Status/Value). Every cell filled "
              "with specific, useful content. Language: " + language + ". NEVER invent false facts; if the request is "
              "about real things, only use true information." + facts)
    text = ""
    for attempt in range(2):
        r = generate(prompt, fast=False, max_output_tokens=min(32000, n * 120 + 1500), temperature=0.6)
        text = (r.text or "").strip()
        text = re.sub(r"^```(?:markdown)?\s*|\s*```$", "", text)
        got = sum(1 for l in text.splitlines() if l.strip().startswith("|")) - 2
        if got >= n * 0.9 or attempt:
            break
        prompt += f"\n\nYou gave only {got} rows; give ALL {n} rows."
    return text


@tool("WRITER BRAIN: write a complete, well-structured, beautifully formatted piece (email, letter, report, guide, "
      "article, proposal…) of a given length using the strong text model. Use it for ANY email longer than a few "
      "lines and for every document; then pass the returned text unchanged to email_send(body=…) or "
      "make_document(content=…). For documents you can also just call make_document with brief+pages.",
      kind=("str", "email / letter / report / guide / article / proposal / notes"),
      brief=("str", "Everything the owner wants in it: topic, points, facts, tone, who it is for"),
      pages=("str", "Length in pages, e.g. '0.5', '1', '4' (about 450 words per page)", False),
      style=("str", "Style name (any of the 50; e.g. designed, decorative, corporate, birthday)", False),
      language=("str", "English / Hindi / Hinglish", False))
def compose_writing(kind: str, brief: str, pages: str = "1", style: str = "designed", language: str = "English"):
    try:
        p = float(re.findall(r"[\d.]+", str(pages))[0]) if re.findall(r"[\d.]+", str(pages)) else 1.0
    except Exception:
        p = 1.0
    text = write(kind, brief, p, style, language)
    return {"text": text, "words": len(re.findall(r"\w+", text)), "pages_target": p,
            "next": "Pass this text unchanged as body/content. Don't shorten it."}
