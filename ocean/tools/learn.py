"""OCEAN learns from the owner: when she is corrected or shown a better way, she OFFERS to remember the lesson and
saves it only after the owner's yes (owner's rule). Saved lessons are added to her instructions every session, so
she keeps getting better. Bigger improvements to her own code go through self_upgrade."""
import json
import time

from ..config import DATA_DIR
from ..core import tool

FILE = DATA_DIR / "lessons.json"


def lessons():
    try:
        return json.loads(FILE.read_text(encoding="utf-8"))
    except Exception:
        return []


def prompt_block():
    ls = lessons()
    if not ls:
        return ""
    lines = "\n".join(f"- {x['lesson']}" for x in ls[-60:])
    return f"\n\nLESSONS THE OWNER TAUGHT YOU (always follow these):\n{lines}\n"


@tool("Remember a lesson the owner taught you (a correction, a preference, a better way to do something) so you do "
      "it right every time from now on. ONLY after the owner said yes to saving it (ask: 'Kya main ye yaad rakh "
      "loon?'). Write the lesson as one clear instruction.",
      lesson=("str", "The lesson as one clear instruction, e.g. 'Send emails to Alex in English'"),
      confirmed=("bool", "true only after the owner said yes"))
def learn_lesson(lesson: str, confirmed: bool):
    if not confirmed:
        return {"needs_confirmation": f"Save this lesson? '{lesson}'"}
    ls = lessons()
    if any(x["lesson"].lower() == lesson.lower() for x in ls):
        return {"already_known": lesson}
    ls.append({"lesson": lesson.strip(), "t": time.strftime("%Y-%m-%d %H:%M")})
    FILE.write_text(json.dumps(ls, ensure_ascii=False, indent=1), encoding="utf-8")
    return {"learned": lesson, "total_lessons": len(ls), "note": "Active from the next conversation turn."}


@tool("List what you have learned from the owner, or forget a lesson (by words in it).",
      forget=("str", "Words of a lesson to forget (omit to list)", False))
def lessons_learned(forget: str = ""):
    ls = lessons()
    if forget:
        keep = [x for x in ls if forget.lower() not in x["lesson"].lower()]
        FILE.write_text(json.dumps(keep, ensure_ascii=False, indent=1), encoding="utf-8")
        return {"forgot": len(ls) - len(keep)}
    return {"lessons": [x["lesson"] for x in ls]}
