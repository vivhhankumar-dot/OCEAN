"""OCEAN Web Agent — powered by browser-use (github.com/browser-use/browser-use, ~122k stars).

OCEAN drives a real Chromium window step by step (look → click → type → scroll) to finish web tasks: compare
prices, find info across several sites, fill a public search form, collect a list, check a train / movie timing.
Runs in the background so OCEAN keeps listening; the result comes back as a system message.

Safety (OCEAN's hard rules): no logins / passwords / OTPs, no payments or purchases, no sending messages or
submitting forms with personal data — the agent stops and reports instead.
"""
import asyncio
import threading
import time

from ..config import CFG
from ..core import tool, bus, log

JOB = {"running": False, "task": "", "result": "", "steps": [], "started": 0.0, "stop": False}

RULES = ("\nHARD RULES: never log in or type passwords/OTPs/card numbers, never buy or pay, never send messages, post, "
         "or submit forms containing personal data, never download files. If the task needs any of that, stop and "
         "explain what the user must do themselves. Finish with a short, clear answer (bullet points, Hinglish is fine).")


def _run(task, max_steps):
    from browser_use import Agent, Browser
    try:
        from browser_use import ChatGoogle
    except ImportError:
        from browser_use.llm import ChatGoogle
    llm = ChatGoogle(model=CFG.get("web_agent_model", "gemini-3.6-flash"), api_key=CFG["api_key"])

    def on_step(*a, **k):
        JOB["steps"].append(time.strftime("%H:%M:%S"))
        bus.emit("toast", text=f"🌐 Web agent: step {len(JOB['steps'])}")

    async def go():
        kw = {}
        try:
            agent = Agent(task=task + RULES, llm=llm, browser=Browser("chromium"), register_new_step_callback=on_step)
        except TypeError:
            agent = Agent(task=task + RULES, llm=llm, browser=Browser("chromium"))
        hist = await agent.run(max_steps=max_steps)
        try:
            return hist.final_result() or "(no final answer)"
        except Exception:
            return str(hist)[-2000:]
    return asyncio.run(go())


def _job(task, max_steps):
    t0 = time.time()
    try:
        res = _run(task, max_steps)
    except Exception as e:
        log.exception("web agent")
        res = f"Web agent error: {e}"
    try:
        from ..guard import scan
        res, hits = scan(res)
        if hits:
            res += f"\n\n[🛡️ {len(hits)} hidden instruction(s) from a website were blocked]"
    except Exception:
        pass
    JOB.update(running=False, result=res)
    secs = round(time.time() - t0)
    bus.emit("ai_doc", title="🌐 Web agent", text=f"**Task:** {task}\n\n{res}")
    bus.emit("system_say", text=f"(System: the web agent finished '{task[:120]}' in {secs}s. Result: {res[:1500]}\n"
             "Tell the user the answer briefly.)")


@tool("WEB AGENT (browser-use): OCEAN opens a real browser and does a multi-step web task by herself — compare prices "
      "across sites, find and collect info from several pages, check timings/availability, research something that "
      "needs clicking around. Runs in the background (30 s - 3 min). Never logs in, pays or submits personal data. NEVER for "
      "sending messages/emails/posts/DMs (use whatsapp_send, email_send, instagram_send — they ask the owner first).",
      task=("str", "The full task in plain words, with what answer to bring back"),
      max_steps=("int", "Step limit (default 25)", False))
def web_agent(task: str, max_steps: int = 25):
    import re as _re
    if _re.search(r"\b(send|message|msg|reply|dm|whatsapp|email|e-mail|mail|post|tweet|comment|bhej)", task, _re.I):
        return {"error": "web_agent never sends messages, emails, DMs or posts. Use whatsapp_send / email_send / "
                         "instagram_send, which first ask the owner to confirm."}
    if JOB["running"]:
        return {"busy": JOB["task"][:120]}
    JOB.update(running=True, task=task, result="", steps=[], started=time.time(), stop=False)
    threading.Thread(target=_job, args=(task, int(max_steps or 25)), daemon=True, name="webagent").start()
    return {"started": True, "note": "Runs in the background; tell the user you started it. The result arrives as a "
                                     "system message."}


@tool("Status of the running web agent task.")
def web_agent_status():
    return {"running": JOB["running"], "task": JOB["task"][:200], "steps": len(JOB["steps"]),
            "seconds": round(time.time() - JOB["started"]) if JOB["started"] else 0, "result": JOB["result"][:1500]}
