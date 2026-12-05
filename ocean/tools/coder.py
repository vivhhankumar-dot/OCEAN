"""Coding Mode: OCEAN builds real software — apps, websites, Android APKs, scripts, bug fixes.

Engine: OCEAN's own Gemini agent loop (free) — plans, writes files, installs packages, builds, runs, reads errors
and fixes them until it works (write / read / run / fix, up to 40 steps).

Everything happens inside one project folder (Desktop/OCEAN-Projects/<name> or a folder the user names).
"""
import json
import os
import re
import shutil
import subprocess
import threading
import time
from pathlib import Path

from ..config import CFG, DATA_DIR, save as cfg_save
from ..core import tool, bus, bg, log

CREATE_NO_WINDOW = 0x08000000
SESS_FILE = DATA_DIR / "code_sessions.json"
JOB = {"running": False, "task": "", "folder": "", "engine": "", "log": [], "proc": None, "stop": False,
       "result": "", "started": 0.0}

def _projects_root():
    from .files import known_folders
    return known_folders().get("desktop", Path.home() / "Desktop") / "OCEAN-Projects"


def _say(msg):
    JOB["log"].append(msg)
    JOB["log"] = JOB["log"][-60:]
    bus.emit("toast", text=msg[:120])


def _sessions():
    try:
        return json.loads(SESS_FILE.read_text(encoding="utf-8"))
    except Exception:
        return {}


def _slug(s):
    s = re.sub(r"[^\w\- ]+", "", s or "").strip().replace(" ", "-")
    return s[:40] or time.strftime("project-%m%d-%H%M")


# ---------------------------------------------------------------------------------------- Gemini agent
GEM_SYS = """You are an expert software engineer agent working on Windows 11 inside ONE project folder.
Tools on the machine: PowerShell, node/npm, python/pip, git, Java JDK. Build exactly what the user asks, end to end,
and make it actually work: write files, install packages, run/build/test, read errors, fix, repeat.
Reply ONLY with JSON: {"thought": "short", "actions": [ ... ], "done": false, "summary": ""}
Actions: {"op":"write","path":"rel/path","content":"full file text"} | {"op":"read","path":"rel/path"} |
{"op":"list"} | {"op":"run","cmd":"PowerShell command (runs in the project folder, 180 s limit)"}.
Write COMPLETE files (no '...'). Don't start servers that never exit — just check they start (e.g. a build or a
quick test). When it works set "done": true and "summary": 3-5 short Hinglish lines (what, where, how to run).
Never touch anything outside the folder, never delete user data, never publish/deploy/push."""


def _inside(folder, rel):
    p = (Path(folder) / rel).resolve()
    if not str(p).lower().startswith(str(Path(folder).resolve()).lower()):
        raise ValueError("path outside project")
    return p


def _gem_act(folder, a):
    from .apps import DANGER
    op = a.get("op")
    try:
        if op == "write":
            p = _inside(folder, a["path"])
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(a.get("content", ""), encoding="utf-8")
            _say(f"✍️ likh rahi hoon: {p.name}")
            return f"wrote {a['path']} ({len(a.get('content', ''))} chars)"
        if op == "read":
            return _inside(folder, a["path"]).read_text(encoding="utf-8", errors="replace")[:20000]
        if op == "list":
            fs = [str(x.relative_to(folder)) for x in Path(folder).rglob("*")
                  if x.is_file() and "node_modules" not in x.parts and ".git" not in x.parts][:300]
            return "\n".join(fs) or "(empty)"
        if op == "run":
            c = a.get("cmd", "")
            if DANGER.search(c):
                return "REFUSED: destructive command"
            _say(f"▶ {c[:90]}")
            r = subprocess.run(["powershell", "-NoProfile", "-Command", c], cwd=folder, capture_output=True, text=True,
                               encoding="utf-8", errors="replace", timeout=180, creationflags=CREATE_NO_WINDOW)
            out = (r.stdout + r.stderr)[-6000:]
            return f"exit {r.returncode}\n{out}"
    except subprocess.TimeoutExpired:
        return "TIMEOUT after 180 s (if it is a server, that means it started)"
    except Exception as e:
        return f"ERROR {e}"
    return "unknown op"


def _run_gemini(task, folder):
    from google.genai import types
    from .computer import generate
    model = CFG.get("coder_model", "gemini-3.8-flash")
    hist = [types.Content(role="user", parts=[types.Part(text=f"Project folder: {folder}\nTASK: {task}\n"
                                                              f"Files now:\n{_gem_act(folder, {'op': 'list'})}")])]
    wrote = 0
    for step in range(40):
        if JOB["stop"]:
            return "Ruk gayi (stop bola gaya)."
        r = generate(hist, model, fast=False, temperature=0.2, system_instruction=GEM_SYS,
                     response_mime_type="application/json")
        txt = (r.text or "").strip()
        hist.append(types.Content(role="model", parts=[types.Part(text=txt)]))
        try:
            j = json.loads(re.sub(r"^```(json)?|```$", "", txt).strip())
        except Exception:
            hist.append(types.Content(role="user", parts=[types.Part(text="Invalid JSON. Reply with the JSON object only.")]))
            continue
        if j.get("thought"):
            JOB["log"].append("💭 " + j["thought"][:200])
        outs = [f"[{a.get('op')} {a.get('path') or a.get('cmd', '')}]\n{_gem_act(folder, a)}" for a in j.get("actions", [])]
        wrote += sum(1 for a in j.get("actions", []) if a.get("op") == "write")
        if j.get("done") and not j.get("actions"):
            if not wrote and step < 3:                 # "done" without changing anything = it skipped the work
                hist.append(types.Content(role="user", parts=[types.Part(text=(
                    "You have not changed any file yet. First READ the relevant files (list/read), then WRITE the "
                    "changes that implement the task. Only then set done=true."))]))
                continue
            return j.get("summary") or "Ho gaya."
        if j.get("done"):
            hist.append(types.Content(role="user", parts=[types.Part(text="Results:\n" + "\n\n".join(outs)[-30000:] +
                                                                    "\nIf everything worked, reply done=true with no actions.")]))
            continue
        hist.append(types.Content(role="user", parts=[types.Part(text="Results:\n" + "\n\n".join(outs)[-30000:])]))
    return "40 steps ho gaye — kaam kaafi aage hai par shayad poora nahi. 'code status' ya 'aage badhao' bolo."


# ---------------------------------------------------------------------------------------- job runner
def _job(task, folder, engine, cont):
    t0 = time.time()
    name = Path(folder).name
    res = None
    try:
        if not JOB["stop"]:
            JOB["engine"] = "Gemini"
            _say(f"🧠 Gemini coder se bana rahi hoon: {name}")
            res = _run_gemini(task, folder)
    except Exception as e:
        log.exception("code job")
        res = f"Error aa gaya: {e}"
    JOB.update(running=False, result=res or "", proc=None)
    mins = max(1, round((time.time() - t0) / 60))
    _say(f"✅ Coding kaam khatam ({mins} min) — {name}")
    bus.emit("ai_doc", title=f"💻 {name}", text=f"**Folder:** {folder}\n**Engine:** {JOB['engine']}\n\n{res}")
    bus.emit("system_say", text=f"(System: the coding job '{task[:120]}' finished in {mins} min using {JOB['engine']}. "
             f"Folder: {folder}. Result: {(res or '')[:1500]}\nTell the user briefly in your own words and offer to "
             "open it (open_project).)")
    try:
        from . import phone
        phone.send(f"💻 OCEAN: '{task[:80]}' ka kaam ho gaya ({mins} min).\n📁 {folder}\n\n{(res or '')[:1500]}")
    except Exception:
        pass


@tool("CODING MODE: build or fix real software end to end like a senior engineer — apps, websites, Android APKs, "
      "games, scripts, Chrome extensions, bots, APIs, AI apps, bug fixes in an existing project. Runs in the background "
      "(minutes) with OCEAN's own Gemini coder: plans, writes all files, installs, builds, tests, fixes. "
      "Pass a DETAILED spec (features, screens, style, platform) built from what the user said. Use continue_last=true "
      "for changes to the same project ('isme dark mode add karo').",
      task=("str", "Full detailed description of what to build / fix"),
      project=("str", "Short project name, e.g. 'todo-app' (new folder in Desktop/OCEAN-Projects)", False),
      folder=("str", "Existing folder to work in instead (full path), e.g. to fix a project", False),
      continue_last=("bool", "true = keep working on the last project with its memory", False))
def code_task(task: str, project: str = "", folder: str = "", continue_last: bool = False):
    if JOB["running"]:
        return {"busy": f"Already working on: {JOB['task'][:100]}", "last_steps": JOB["log"][-5:]}
    if continue_last and not folder:
        folder = CFG.get("last_code_folder", "")
    if folder:
        f = Path(folder).expanduser()
        if not f.is_dir():
            return {"error": f"folder not found: {folder}"}
    else:
        f = _projects_root() / _slug(project or task[:30])
        f.mkdir(parents=True, exist_ok=True)
    folder = str(f)
    cfg_save(last_code_folder=folder)
    JOB.update(running=True, task=task, folder=folder, engine="", log=[], stop=False, result="", started=time.time())
    bg(lambda: _job(task, folder, "gemini", continue_last or bool(_sessions().get(folder))))
    return {"started": True, "folder": folder, "engine": "Gemini",
            "note": "Runs in background; you'll get a system message when done. Tell the user it started and roughly "
                    "how long (simple: 2-5 min, big app/APK: 10-30 min). They can keep talking to you meanwhile."}


@tool("Progress of the current / last coding job (what OCEAN's coder is doing right now).")
def code_status():
    el = round((time.time() - JOB["started"]) / 60, 1) if JOB["started"] else 0
    return {"running": JOB["running"], "task": JOB["task"][:200], "folder": JOB["folder"], "engine": JOB["engine"],
            "minutes": el, "recent_steps": JOB["log"][-8:], "result": JOB["result"][:1500]}


@tool("Stop the running coding job.")
def code_stop():
    JOB["stop"] = True
    p = JOB.get("proc")
    if p and p.poll() is None:
        subprocess.run(["taskkill", "/T", "/F", "/PID", str(p.pid)], capture_output=True, creationflags=CREATE_NO_WINDOW)
    return {"stopped": JOB["running"]}


@tool("Open a coding project: in VS Code, in File Explorer, or run it (opens index.html / the APK folder / starts it).",
      how=("str", "vscode, folder or run", False, ["vscode", "folder", "run"]),
      folder=("str", "Project folder (default: the last one)", False))
def open_project(how: str = "vscode", folder: str = ""):
    f = Path(folder or CFG.get("last_code_folder", ""))
    if not f.is_dir():
        return {"error": "no project folder yet"}
    if how == "folder":
        os.startfile(str(f))
        return {"opened": str(f)}
    if how == "run":
        for pat in ("index.html", "dist/index.html", "build/index.html", "**/outputs/apk/**/*.apk", "*.apk",
                    "main.py", "app.py"):
            hits = sorted(f.glob(pat))
            if hits:
                h = hits[0]
                if h.suffix == ".apk":
                    os.startfile(str(h.parent))
                elif h.suffix == ".py":
                    subprocess.Popen(["cmd", "/c", "start", "cmd", "/k", "python", h.name], cwd=str(h.parent))
                else:
                    os.startfile(str(h))
                return {"opened": str(h)}
        if (f / "package.json").exists():
            subprocess.Popen(["cmd", "/c", "start", "cmd", "/k", "npm", "run", "dev"], cwd=str(f))
            return {"started": "npm run dev"}
        os.startfile(str(f))
        return {"opened": str(f), "note": "no obvious entry point; opened the folder"}
    code = shutil.which("code") or str(Path(os.environ.get("LOCALAPPDATA", "")) / "Programs/Microsoft VS Code/Code.exe")
    try:
        subprocess.Popen([code, str(f)], creationflags=CREATE_NO_WINDOW)
    except Exception:
        os.startfile(str(f))
    return {"opened": str(f)}


# ---------------------------------------------------------------------------------------- modes
MODES = {
    "coding": """CODING MODE is ON. You are also a senior software engineer. For anything about building or fixing
software (app, website, APK, game, script, extension, bot, API, bug/error) call code_task
with a DETAILED spec — fill in sensible features/design yourself; ask at most ONE short question only if the request
is truly ambiguous. While it runs, keep chatting normally; use code_status if asked 'kahan tak hua'. When it
finishes, explain briefly and offer open_project. Explain code simply if asked. For coding questions (concepts,
'ye error kyun aaya') answer directly like an expert.""",
    "study": """STUDY MODE is ON. You are the user's personal teacher. For every question: teach step by step
(intuition → concept → example → common mistake → 1-line recap), simple Hinglish, check understanding with one
small question, and adapt to their level. Use explain_topic / solve_problem / make_quiz / make_flashcards /
study_plan / study_timer when they fit. Encourage, keep focus, suggest a short break after long sessions.
Don't give only the final answer for homework — show the method.""",
}


def mode_block():
    on = [m for m in ("coding", "study") if CFG.get(f"mode_{m}")]
    return "\n".join(MODES[m] for m in on)


@tool("Turn OCEAN's special modes on or off: coding mode (builds apps/websites/APKs, fixes code) and study mode "
      "(personal teacher). Both can be on together.",
      mode=("str", "coding, study, or all", True, ["coding", "study", "all"]),
      on=("bool", "true = on, false = off", False))
def set_mode(mode: str, on: bool = True):
    ms = ["coding", "study"] if mode == "all" else [mode]
    cfg_save(**{f"mode_{m}": bool(on) for m in ms})
    bus.emit("toast", text=("🟢 " if on else "⚪ ") + " + ".join(m.title() for m in ms) + (" Mode ON" if on else " Mode OFF"))
    res = {"modes": {m: bool(CFG.get(f"mode_{m}")) for m in ("coding", "study")}}
    if on:
        res["follow_now"] = "\n".join(MODES[m] for m in ms)
    return res
