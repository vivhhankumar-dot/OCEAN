"""OCEAN's long-term memory — learns by itself, stays tiny.

One small SQLite file (~/.ocean/memory.db, usually < 200 KB):
  facts  — short durable facts about the user (preferences, people, projects, routines), scored by importance
  diary  — one 1-2 line summary per day of what happened
  habits — counters of what the user asks for, by hour of day (no transcripts are stored)
Every few turns a fast Gemini model reads the latest conversation and pulls out new facts; duplicates are merged,
and when the store is full the least useful facts are dropped."""
import difflib
import json
import sqlite3
import threading
import time

from .config import DATA_DIR, MEMORY_PATH
from .core import bus, log, tool, bg

DB = DATA_DIR / "memory.db"
MAX_FACTS = 400
_lock = threading.RLock()


def _c():
    c = sqlite3.connect(str(DB), timeout=10, check_same_thread=False)
    c.execute("CREATE TABLE IF NOT EXISTS facts(id INTEGER PRIMARY KEY, text TEXT, kind TEXT, imp INTEGER,"
              " created REAL, used REAL, uses INTEGER DEFAULT 0)")
    c.execute("CREATE TABLE IF NOT EXISTS diary(day TEXT PRIMARY KEY, summary TEXT)")
    c.execute("CREATE TABLE IF NOT EXISTS habits(k TEXT PRIMARY KEY, n INTEGER, last REAL)")
    return c


def _migrate():
    """Bring over facts saved by the old memory.json (once)."""
    if MEMORY_PATH.exists():
        try:
            for x in json.loads(MEMORY_PATH.read_text(encoding="utf-8")):
                add_fact(x.get("fact", ""), "note", 3)
            MEMORY_PATH.rename(MEMORY_PATH.with_suffix(".json.migrated"))
        except Exception:
            log.exception("memory migrate")


def _norm(t):
    return " ".join(t.lower().split())


def add_fact(text, kind="note", imp=3):
    text = (text or "").strip()
    if len(text) < 4:
        return None
    text = text[:220]
    now = time.time()
    with _lock:
        c = _c()
        rows = c.execute("SELECT id,text,imp FROM facts").fetchall()
        n = _norm(text)
        for fid, old, oimp in rows:                      # merge near-duplicates instead of piling up
            if difflib.SequenceMatcher(None, n, _norm(old)).ratio() > 0.82:
                c.execute("UPDATE facts SET text=?, imp=?, used=? WHERE id=?",
                          (text if len(text) >= len(old) else old, max(int(imp), oimp), now, fid))
                c.commit()
                return fid
        cur = c.execute("INSERT INTO facts(text,kind,imp,created,used,uses) VALUES(?,?,?,?,?,0)",
                        (text, kind, int(imp), now, now))
        c.commit()
        _prune(c)
        return cur.lastrowid


def _prune(c):
    n = c.execute("SELECT COUNT(*) FROM facts").fetchone()[0]
    if n > MAX_FACTS:
        # least useful = low importance, rarely used, not touched for long
        c.execute("DELETE FROM facts WHERE id IN (SELECT id FROM facts ORDER BY imp*3 + MIN(uses,10) + "
                  "(used/86400.0)/30 ASC LIMIT ?)", (n - MAX_FACTS,))
        c.commit()


def top_facts(limit=45):
    with _lock:
        c = _c()
        rows = c.execute("SELECT id,text,kind FROM facts ORDER BY imp DESC, used DESC LIMIT ?", (limit,)).fetchall()
    return rows


def prompt_block():
    """Compact memory section for OCEAN's system prompt."""
    facts = top_facts()
    lines = [f"- {t}" for _, t, _ in facts] or ["- (nothing yet — learn about the user as you talk)"]
    with _lock:
        c = _c()
        days = c.execute("SELECT day,summary FROM diary ORDER BY day DESC LIMIT 3").fetchall()
        habits = c.execute("SELECT k,n FROM habits ORDER BY n DESC LIMIT 8").fetchall()
    out = "What you remember about the user:\n" + "\n".join(lines)
    if days:
        out += "\nRecent days (your diary):\n" + "\n".join(f"- {d}: {s}" for d, s in reversed(days))
    if habits:
        out += "\nTheir habits (what they use most, by time of day): " + ", ".join(f"{k} ×{n}" for k, n in habits)
    return out


def count_habit(tool_name):
    if tool_name in ("remember", "forget", "recall_memory", "date_time"):
        return
    h = time.localtime().tm_hour
    part = "morning" if 5 <= h < 12 else "afternoon" if h < 17 else "evening" if h < 22 else "night"
    with _lock:
        c = _c()
        c.execute("INSERT INTO habits VALUES(?,1,?) ON CONFLICT(k) DO UPDATE SET n=n+1, last=excluded.last",
                  (f"{tool_name}@{part}", time.time()))
        c.commit()


# ------------------------------------------------------------------ tools
@tool("Remember something permanently in OCEAN's local memory — ONLY when the user explicitly says to remember it "
      "('yaad rakho', 'remember this').",
      fact=("str", "The fact, short and clear"),
      kind=("str", "preference / person / project / routine / date / note", False,
            ["preference", "person", "project", "routine", "date", "note"]),
      importance=("int", "1-5 (5 = very important)", False))
def remember(fact: str, kind: str = "note", importance: int = 3):
    fid = add_fact(fact, kind, max(1, min(5, int(importance))))
    bus.emit("memory_changed")
    return {"saved": fact, "id": fid}


@tool("Search OCEAN's long-term memory (facts + diary) for anything about a topic.",
      query=("str", "Words to look for"))
def recall_memory(query: str):
    words = [w for w in query.lower().split() if len(w) > 2] or [query.lower()]
    with _lock:
        c = _c()
        facts = c.execute("SELECT id,text FROM facts").fetchall()
        diary = c.execute("SELECT day,summary FROM diary").fetchall()
        hits = [(fid, t) for fid, t in facts if any(w in t.lower() for w in words)]
        for fid, _ in hits:
            c.execute("UPDATE facts SET uses=uses+1, used=? WHERE id=?", (time.time(), fid))
        c.commit()
    return {"facts": [t for _, t in hits[:20]],
            "diary": [f"{d}: {s}" for d, s in diary if any(w in s.lower() for w in words)][:10]}


@tool("Forget remembered facts containing these words (the user asked OCEAN to forget something).",
      words=("str", "Words to match"))
def forget(words: str):
    with _lock:
        c = _c()
        n = c.execute("DELETE FROM facts WHERE lower(text) LIKE ?", (f"%{words.lower()}%",)).rowcount
        c.commit()
    bus.emit("memory_changed")
    return {"forgot": n}


# ------------------------------------------------------------------ automatic learning
LEARN_RULES = """You maintain the long-term memory of a personal AI assistant called OCEAN.
From the conversation excerpt, extract ONLY durable, useful facts about the user: preferences, likes/dislikes,
people in their life, their projects/channels/work, routines, goals, important dates, how they like OCEAN to
behave. Skip temporary things (current volume, one-off searches, weather), skip anything OCEAN said about itself,
and never store passwords, keys, card or ID numbers. Write each fact as one short English sentence about "the user".
Also write a one-sentence diary note of what happened in this excerpt (English).
Return JSON only: {"facts":[{"text":"...","kind":"preference|person|project|routine|date|note","imp":1-5}],
"diary":"..."}"""


class Learner:
    def __init__(self):
        self.turns = []              # [(user, ocean)]
        self.u, self.a = "", ""
        self.last_learn = time.time()
        self.busy = False

    def on_event(self, kind, d):
        if kind == "user_text" or kind == "user_typed":
            self.u += (" " if self.u else "") + d.get("text", "")
        elif kind == "ai_text":
            self.a += d.get("text", "")
        elif kind == "turn_end":
            if self.u.strip() or self.a.strip():
                self.turns.append((self.u.strip()[:400], self.a.strip()[:400]))
            self.u, self.a = "", ""
            if len(self.turns) >= 6 or (self.turns and time.time() - self.last_learn > 300):
                self.learn_soon()
        elif kind == "tool" and d.get("state") == "done":
            bg(count_habit, d.get("name", ""))

    def learn_soon(self):
        if self.busy or not self.turns:
            return
        self.busy = True
        turns, self.turns = self.turns, []
        bg(self._learn, turns)

    def _learn(self, turns):
        try:
            from .tools.computer import generate
            from .config import CFG
            convo = "\n".join(f"USER: {u}\nOCEAN: {a}" for u, a in turns)
            known = "\n".join(t for _, t, _ in top_facts(60))
            r = generate(f"Already known (don't repeat):\n{known}\n\nConversation:\n{convo}",
                         "gemini-3.1-flash-lite", temperature=0.2, response_mime_type="application/json",
                         system_instruction=LEARN_RULES)
            data = json.loads(r.text or "{}")
            added = 0
            for f in data.get("facts", [])[:8]:
                if add_fact(f.get("text", ""), f.get("kind", "note"), max(1, min(5, int(f.get("imp", 3))))):
                    added += 1
            if data.get("diary"):
                day = time.strftime("%Y-%m-%d")
                with _lock:
                    c = _c()
                    row = c.execute("SELECT summary FROM diary WHERE day=?", (day,)).fetchone()
                    s = ((row[0] + " ") if row else "") + data["diary"].strip()
                    c.execute("INSERT OR REPLACE INTO diary VALUES(?,?)", (day, s[-600:]))
                    c.execute("DELETE FROM diary WHERE day < ?", (time.strftime("%Y-%m-%d",
                              time.localtime(time.time() - 120 * 86400)),))     # keep ~4 months of diary
                    c.commit()
            if added:
                bus.emit("memory_changed")
                bus.emit("toast", text=f"🧠 OCEAN learned {added} new thing{'s' if added > 1 else ''} about you")
            log.info("memory learned %d facts", added)
        except Exception:
            log.exception("memory learn")
        finally:
            self.last_learn = time.time()
            self.busy = False


LEARNER = Learner()


def start():
    """User rule (2026-11-28): OCEAN remembers ONLY what the user asks her to remember.
    Auto-learning, diary and habit counting stay off unless 'auto_learn' is switched on in config."""
    _migrate()
    from .config import CFG
    if CFG.get("auto_learn"):
        bus.subscribe(LEARNER.on_event)


# ------------------------------------------------------------------ for the UI
def list_all():
    with _lock:
        c = _c()
        facts = c.execute("SELECT id,text,kind,imp FROM facts ORDER BY imp DESC, used DESC").fetchall()
        diary = c.execute("SELECT day,summary FROM diary ORDER BY day DESC LIMIT 14").fetchall()
    size_kb = round(DB.stat().st_size / 1024, 1) if DB.exists() else 0
    return {"facts": [{"id": i, "text": t, "kind": k, "imp": p} for i, t, k, p in facts],
            "diary": [{"day": d, "text": s} for d, s in diary], "size_kb": size_kb}


def delete(fid):
    with _lock:
        c = _c()
        c.execute("DELETE FROM facts WHERE id=?", (int(fid),))
        c.commit()
