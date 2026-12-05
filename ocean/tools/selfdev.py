"""OCEAN self-upgrade: she changes her OWN code when the user asks ("apna UI badlo", "camera mein ye add karo",
"hologram mein colors daalo"), tests it, and installs the new version — with an automatic safety net.

Flow:  self_upgrade(request)  → git snapshot → Gemini coding engine edits the source using
       DEVELOPER_GUIDE.md as its guide → checks (py_compile, node --check) → one automatic fix round if a check fails →
       commit, or roll back to the snapshot → OCEAN tells the user what changed and asks to install.
       self_apply()   → rebuilds OCEAN.exe in a separate process and restarts her (≈1-2 min).
       self_rollback() → back to the previous version (then self_apply).
"""
import os
import subprocess
import sys
import threading
import time
from pathlib import Path

from ..config import CFG, save as cfg_save
from ..core import tool, bus, log

CREATE_NO_WINDOW = 0x08000000
JOB = {"running": False, "request": "", "log": [], "result": "", "started": 0.0, "pending_install": False}


def source_dir() -> Path:
    """Where OCEAN's source code lives (the exe runs from a copy, so this is configured / auto-detected)."""
    if CFG.get("source_dir") and Path(CFG["source_dir"], "ocean", "app.py").exists():
        return Path(CFG["source_dir"])
    if not getattr(sys, "frozen", False):
        p = Path(__file__).resolve().parents[2]
        if (p / "ocean" / "app.py").exists():
            cfg_save(source_dir=str(p))
            return p
    from .files import known_folders
    p = known_folders().get("desktop", Path.home() / "Desktop") / "OCEAN"
    return p


def _venv_python():
    p = Path.home() / ".ocean-venv" / "Scripts" / "python.exe"
    return str(p) if p.exists() else "python"


def _git(*args, cwd=None):
    r = subprocess.run(["git", *args], cwd=str(cwd or source_dir()), capture_output=True, text=True,
                       encoding="utf-8", errors="replace", creationflags=CREATE_NO_WINDOW)
    return r.returncode, (r.stdout + r.stderr).strip()


def _say(msg):
    JOB["log"].append(msg)
    JOB["log"] = JOB["log"][-60:]
    bus.emit("toast", text=msg[:120])


def _changed_files():
    _, out = _git("ls-files", "-m", "-o", "--exclude-standard")      # modified + new files, one clean path per line
    return sorted({l.strip().strip('"') for l in out.splitlines() if l.strip()})


# Safety files: a self-upgrade (or a GitHub repo added "into_ocean") may never change these — any edit is reverted.
PROTECTED = ("ocean/guard.py", "ocean/tools/security.py", "ocean/tools/selfdev.py", "DEVELOPER_GUIDE.md")


def _restore_protected(base):
    """Undo edits to PROTECTED files made by the coding engine. Returns the list that was restored."""
    touched = [f for f in _changed_files() if f.replace("\\", "/") in PROTECTED]
    for f in touched:
        _git("checkout", base, "--", f)
    if touched:
        log.warning("self-upgrade tried to change protected files, reverted: %s", touched)
    return touched


def _checks(files):
    """Return '' if everything compiles, else the error text."""
    root = source_dir()
    errs = []
    for f in files:
        p = root / f
        if not p.exists():
            continue
        if f.endswith(".py"):
            r = subprocess.run([_venv_python(), "-m", "py_compile", str(p)], capture_output=True, text=True,
                               creationflags=CREATE_NO_WINDOW)
            if r.returncode:
                errs.append(f"{f}: {r.stderr.strip()[-800:]}")
        elif f.endswith(".js"):
            r = subprocess.run(["node", "--check", str(p)], capture_output=True, text=True, creationflags=CREATE_NO_WINDOW)
            if r.returncode:
                errs.append(f"{f}: {r.stderr.strip()[-800:]}")
    return "\n".join(errs)


def _engine(task):
    """Run the best available coder on OCEAN's own source folder. Returns (result_text, engine_name)."""
    from . import coder
    root = str(source_dir())
    return coder._run_gemini(task, root), "Gemini coder"


BRIEF = ("You are upgrading OCEAN — the AI assistant whose source code is THIS folder (read DEVELOPER_GUIDE.md first; follow "
         "its layout and rules). Make the smallest clean change that fully does what the owner asked, keep every "
         "existing feature working, and don't touch secrets or build files. NEVER edit ocean/guard.py, "
         "ocean/tools/security.py, ocean/tools/selfdev.py or DEVELOPER_GUIDE.md, and never weaken a safety rule. Do NOT run build.ps1 or start OCEAN. "
         "Verify with py_compile / node --check. Final message (read aloud): 2-4 short Hinglish lines — what you "
         "changed and how the owner can see/use it.\n\nOWNER'S REQUEST: ")


def _job(request):
    t0 = time.time()
    root = source_dir()
    try:
        if not (root / ".git").exists():
            _git("init", "-q")
            _git("config", "user.name", "OCEAN")
            _git("config", "user.email", "ocean@localhost")
        _git("add", "-A")
        _git("commit", "-qm", f"snapshot before: {request[:60]}")
        _, base = _git("rev-parse", "HEAD")
        _say("🧬 Apna code padh rahi hoon…")
        res, engine = _engine(BRIEF + request)
        blocked = _restore_protected(base)
        files = _changed_files()
        if not files:
            JOB["result"] = f"Koi file nahi badli. Engine ne kaha: {res[:600]}"
        else:
            err = _checks(files)
            if err:
                _say("🔧 Test fail hua, khud theek kar rahi hoon…")
                res2, engine = _engine(BRIEF + request + "\n\nYour previous attempt FAILED these checks, fix them:\n" + err)
                files = _changed_files()
                err = _checks(files)
            if err:
                _git("reset", "--hard", base)
                _git("clean", "-fd", "ocean")
                JOB["result"] = f"Upgrade fail hua, isliye maine sab wapas pehle jaisa kar diya. Error: {err[:400]}"
            else:
                _git("add", "-A")
                _git("commit", "-qm", f"OCEAN self-upgrade: {request[:70]}")
                JOB["pending_install"] = True
                JOB["result"] = f"{res}\n\nBadli files: {', '.join(files[:8])}"
        JOB["engine"] = engine
    except Exception as e:
        log.exception("self upgrade")
        JOB["result"] = f"Self-upgrade error: {e}"
    JOB["running"] = False
    mins = max(1, round((time.time() - t0) / 60))
    bus.emit("ai_doc", title="🧬 Self-upgrade", text=f"**Request:** {request}\n\n{JOB['result']}")
    ask = (" Ask the user: 'Naya version install karun? Main 1-2 minute ke liye restart hoongi.' and call self_apply "
           "only after a clear yes.") if JOB["pending_install"] else ""
    bus.emit("system_say", text=f"(System: your self-upgrade '{request[:100]}' finished in {mins} min. "
             f"Result: {JOB['result'][:1200]}\nTell the user briefly.{ask})")


@tool("SELF-UPGRADE: change OCEAN's OWN code/features/UI when the user asks (e.g. 'apna UI badlo', 'camera mein ye "
      "feature add karo', 'hologram mein colors daalo', 'ye kaam tum nahi kar paati, khud seekh lo'). Uses the coding "
      "engine on her own source, tests it, keeps a backup and rolls back if it breaks. Runs in the background "
      "(2-15 min). Pass a DETAILED request in the user's words plus what exactly should change.",
      request=("str", "What to add/change in OCEAN, in detail"))
def self_upgrade(request: str):
    if JOB["running"]:
        return {"busy": JOB["request"][:120], "steps": JOB["log"][-4:]}
    root = source_dir()
    if not (root / "ocean" / "app.py").exists():
        return {"error": f"OCEAN source not found at {root}. Set CFG source_dir."}
    JOB.update(running=True, request=request, log=[], result="", started=time.time(), pending_install=False)
    threading.Thread(target=_job, args=(request,), daemon=True, name="selfdev").start()
    return {"started": True, "note": "Tell the user you're upgrading yourself in the background and will report back. "
                                     "They can keep talking to you."}


@tool("Progress of OCEAN's current self-upgrade.")
def self_upgrade_status():
    return {"running": JOB["running"], "request": JOB["request"][:200], "steps": JOB["log"][-6:],
            "minutes": round((time.time() - JOB["started"]) / 60, 1) if JOB["started"] else 0,
            "result": JOB["result"][:1200], "waiting_to_install": JOB["pending_install"]}


@tool("Install OCEAN's upgraded version: rebuilds OCEAN.exe and restarts her (≈1-2 min). Only after the user said "
      "yes. Say goodbye-ish first ('restart ho rahi hoon, 2 minute mein wapas aati hoon').")
def self_apply():
    root = source_dir()
    build = root / "build.ps1"
    if not build.exists():
        return {"error": "build.ps1 not found"}
    exe = Path.home() / "OCEAN-App" / "OCEAN.exe"
    script = (f"Start-Sleep 4; & powershell -ExecutionPolicy Bypass -File '{build}' *> '{Path.home()}\\.ocean\\logs\\selfbuild.log';"
              f" Start-Process '{exe}'")
    subprocess.Popen(["powershell", "-NoProfile", "-WindowStyle", "Hidden", "-Command", script],
                     creationflags=0x00000008 | 0x00000200, close_fds=True)      # DETACHED + new process group
    JOB["pending_install"] = False
    return {"installing": True, "note": "The build closes OCEAN in a few seconds and opens the new version."}


@tool("Undo OCEAN's last self-upgrade (go back to the previous version). Then call self_apply to install it.")
def self_rollback():
    code, out = _git("log", "--oneline", "-n", "6")
    lines = out.splitlines()
    target = next((l.split()[0] for l in lines[1:] if "snapshot before" in l or "self-upgrade" not in l), None)
    if not target:
        return {"error": "no earlier version found", "history": lines}
    _git("reset", "--hard", target)
    JOB["pending_install"] = True
    return {"rolled_back_to": target, "history": lines[:5], "note": "Ask the user, then call self_apply to install."}


@tool("List OCEAN's recent versions / self-upgrades.")
def self_history():
    _, out = _git("log", "--date=short", "--pretty=%h %ad %s", "-n", "10")
    return {"versions": out.splitlines()}
