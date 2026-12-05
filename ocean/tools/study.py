"""Study tutor: explain any topic, notes, quizzes, flashcards (Anki-ready), step-by-step problem solving from
text / screen / camera / file, exam study plans and a focus (Pomodoro) timer. Saved in Documents/OCEAN Study."""
import csv
import json
import re
import threading
import time
from pathlib import Path

from ..config import CFG
from ..core import tool, bus

TUTOR = """You are OCEAN, a brilliant, patient personal tutor (all subjects: maths, physics, chemistry, biology,
history, geography, economics, English, Hindi, computer science, coding, competitive exams like JEE/NEET/UPSC/SSC,
board exams CBSE/ICSE/state boards). Teach like the best teacher: start from intuition, use simple everyday
examples and analogies (Indian context where it helps), then the proper definition/formula, then a worked
example, then common mistakes and a 2-line recap. Use the language the student asks for (Hindi in Devanagari,
Hinglish in Roman). Use clean Markdown with headings and bullet points; write maths plainly (e.g. v = u + at)."""


def _dir(sub=""):
    from .files import known_folders
    d = known_folders().get("documents", Path.home()) / "OCEAN Study"
    if sub:
        d = d / re.sub(r"[^\w\- ]+", "", sub).strip()[:40]
    return d


def _save(kind, topic, text, subject="", extra=None):
    """User rule: nothing is written to disk unless they ask — show it and keep it in RAM for 'save it'."""
    from .outputs import offer
    offer(kind, topic, text, _dir(subject), extra=extra)
    return "not saved (say 'save it')"


def _ask(contents, json_out=False, think=False):
    from .computer import generate
    cfg = {"temperature": 0.4, "system_instruction": TUTOR}
    if json_out:
        cfg["response_mime_type"] = "application/json"
    return (generate(contents, CFG.get("code_model", CFG["text_model"]), fast=not think, **cfg).text or "").strip()


def _source(topic_or_file):
    """A topic string, or a laptop file (pdf/docx/image/txt) to study from."""
    s = (topic_or_file or "").strip()
    if re.search(r"\.(pdf|docx|txt|md|png|jpe?g|webp)$", s, re.I) or ("\\" in s or "/" in s):
        from .web import doc_parts
        try:
            p, parts = doc_parts(s)
            return parts, p.stem
        except Exception:
            pass
    return [f"Topic: {s}"], s


@tool("Explain any study topic like a great teacher (intuition → definition → example → mistakes → recap) and "
      "save it as notes.",
      topic=("str", "Topic or question, e.g. 'Newton's 3rd law', 'photosynthesis', 'recursion in Python'"),
      level=("str", "Class / level, e.g. 'class 10', 'class 12', 'college', 'beginner'", False),
      language=("str", "Hindi / Hinglish / English", False), subject=("str", "Subject folder name", False))
def explain_topic(topic: str, level: str = "class 10", language: str = "Hinglish", subject: str = ""):
    text = _ask(f"Explain for a {level} student in {language}: {topic}")
    p = _save("explain", topic, f"# {topic}\n\n{text}\n", subject)
    return {"saved": str(p), "summary_for_voice": text[:1200]}


@tool("Make study notes from a topic OR from a file (PDF/Word/photo of the book/notes). Styles: short revision "
      "notes, detailed notes, or a mind-map outline.",
      source=("str", "Topic or file path/name"), style=("str", "short / detailed / mindmap", False,
                                                         ["short", "detailed", "mindmap"]),
      language=("str", "Hindi / Hinglish / English", False), subject=("str", "Subject folder", False))
def make_notes(source: str, style: str = "short", language: str = "Hinglish", subject: str = ""):
    parts, name = _source(source)
    how = {"short": "crisp one-page revision notes: key definitions, formulas, facts, dates, and 5 likely exam questions",
           "detailed": "complete chapter notes with headings, explanations, examples and a summary table",
           "mindmap": "a mind-map style nested outline (topic → subtopics → key points), max 4 levels"}[style]
    text = _ask(parts + [f"Make {how}. Language: {language}."])
    p = _save(f"notes_{style}", name, f"# Notes — {name}\n\n{text}\n", subject)
    return {"saved": str(p), "preview": text[:1500]}


@tool("Create a quiz (MCQ) on a topic or a file and quiz the user: after this returns, ask the questions ONE AT A "
      "TIME out loud, wait for each answer, say right/wrong with a one-line reason, and give the score at the end.",
      source=("str", "Topic or file"), count=("int", "Number of questions (default 5)", False),
      difficulty=("str", "easy / medium / hard", False, ["easy", "medium", "hard"]),
      language=("str", "Hindi / Hinglish / English", False))
def make_quiz(source: str, count: int = 5, difficulty: str = "medium", language: str = "Hinglish"):
    parts, name = _source(source)
    raw = _ask(parts + [f"Make {count} {difficulty} multiple-choice questions in {language}. JSON: "
                        '{"questions":[{"q":"...","options":["A) ..","B) ..","C) ..","D) .."],"answer":"B","why":"..."}]}'],
               json_out=True)
    try:
        qs = json.loads(raw)["questions"]
    except Exception:
        return {"error": "Couldn't build the quiz, try again"}
    md = "\n\n".join(f"**Q{i+1}. {q['q']}**\n" + "\n".join(q["options"]) + f"\n\n> Answer: {q['answer']} — {q['why']}"
                     for i, q in enumerate(qs))
    p = _save("quiz", name, f"# Quiz — {name}\n\n{md}\n")
    return {"saved": str(p), "questions": qs,
            "how_to_run": "Ask one question at a time, wait for the answer, then reveal. Keep score."}


@tool("Make flashcards (question → answer) from a topic or file; shown on screen; 'save it' also writes an Anki/Quizlet CSV.",
      source=("str", "Topic or file"), count=("int", "How many cards (default 15)", False),
      language=("str", "Hindi / Hinglish / English", False))
def make_flashcards(source: str, count: int = 15, language: str = "Hinglish"):
    parts, name = _source(source)
    raw = _ask(parts + [f"Make {count} flashcards in {language} covering the most testable facts. "
                        'JSON: {"cards":[{"front":"question","back":"short answer"}]}'], json_out=True)
    try:
        cards = json.loads(raw)["cards"]
    except Exception:
        return {"error": "Couldn't build flashcards, try again"}
    import io
    buf = io.StringIO()
    csv.writer(buf).writerows([[c["front"], c["back"]] for c in cards])
    md = "\n".join(f"- **{c['front']}** → {c['back']}" for c in cards)
    _save("flashcards", name, f"# Flashcards — {name}\n\n{md}\n", "Flashcards", extra={"csv": buf.getvalue()})
    return {"shown": True, "saved": False, "count": len(cards), "note": "Anki CSV is created only if the user says save"}


@tool("Solve a homework / exam problem step by step (maths, physics, chemistry, coding, any subject). The problem "
      "can be typed, or OCEAN can read it from the SCREEN, the CAMERA (hold the book up), or a FILE.",
      problem=("str", "The problem text, or 'screen' / 'camera' / a file path"),
      language=("str", "Hindi / Hinglish / English", False))
def solve_problem(problem: str, language: str = "Hinglish"):
    from google.genai import types
    p = problem.strip().lower()
    if p in ("screen", "on screen", "screen pe"):
        from .computer import screenshot
        parts = [types.Part.from_bytes(data=screenshot(1600, 85)[0], mime_type="image/jpeg"),
                 "Solve the question(s) visible on this screen."]
    elif p in ("camera", "book", "kitab"):
        from ..vision import CAM
        CAM.acquire("solve")
        try:
            time.sleep(1.2)
            jpg = CAM.jpeg(1280, 90)
        finally:
            CAM.release("solve")
        if not jpg:
            return {"error": "Camera couldn't capture — hold the page steady in good light"}
        parts = [types.Part.from_bytes(data=jpg, mime_type="image/jpeg"), "Solve the question shown in this photo."]
    else:
        parts, _ = _source(problem)
    text = _ask(parts + [f"Solve step by step in {language}: Given → Find → Concept/formula → Steps → Final answer "
                         "(write it on its own line starting with 'Answer:'). Then one line on how to check the answer."], think=True)
    sv = _save("solution", problem[:40] if p not in ("screen", "camera", "book", "kitab") else p, text)
    bus.emit("ai_doc", title="✏️ Solution", text=text, path=str(sv))
    m = re.search(r"Answer:\**\s*(.+)", text)
    return {"final_answer": (m.group(1).strip() if m else ""), "saved": str(sv), "solution": text[:2500]}


@tool("Make a day-by-day study plan for an exam (subjects, chapters, revision days, mock tests) "
      "(shown; saved/remembered only if the user asks).",
      exam=("str", "Exam name, e.g. 'Class 12 boards', 'NEET 2027'"), exam_date=("str", "Exam date, e.g. 2027-03-01"),
      subjects=("str", "Subjects / chapters to cover"), hours_per_day=("int", "Study hours per day", False))
def study_plan(exam: str, exam_date: str, subjects: str, hours_per_day: int = 4):
    today = time.strftime("%Y-%m-%d")
    text = _ask(f"Today is {today}. Make a realistic day-by-day study plan for {exam} on {exam_date}. Subjects/chapters: "
                f"{subjects}. {hours_per_day} hours/day. Include weekly revision days, 2-3 mock tests in the last "
                "phase, buffer days, and the last 3 days only revision. Format as a Markdown table per week.")
    p = _save("plan", exam, f"# Study plan — {exam} ({exam_date})\n\n{text}\n")
    return {"saved": str(p)}


_timer = {"t": None, "end": 0}


@tool("Start a focus/Pomodoro study timer; OCEAN tells the user when it's break time.",
      minutes=("int", "Focus minutes (default 25)", False), topic=("str", "What they're studying", False))
def study_timer(minutes: int = 25, topic: str = ""):
    if _timer["t"]:
        _timer["t"].cancel()
    _timer["end"] = time.time() + minutes * 60

    def done():
        _timer["t"] = None
        bus.emit("toast", text=f"⏰ {minutes} min focus done — take a 5 min break!")
        bus.emit("system_say", text=f"(System: the user's {minutes}-minute study timer for '{topic or 'study'}' just "
                                    "ended. Congratulate them in one line and tell them to take a 5 minute break.)")
    _timer["t"] = threading.Timer(minutes * 60, done)
    _timer["t"].daemon = True
    _timer["t"].start()
    return {"timer": f"{minutes} min", "ends_at": time.strftime("%I:%M %p", time.localtime(_timer["end"]))}
