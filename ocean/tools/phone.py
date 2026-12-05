"""Phone control + alerts through the user's own Telegram bot (free).
Setup: create a bot with @BotFather, paste the token in Settings, then send  /pair <code shown in OCEAN>  from your
phone. Only that paired chat can command OCEAN — every other sender is ignored."""
import json
import random
import threading
import time
import urllib.parse
import uuid

from ..config import CFG, save as cfg_save
from ..core import bus, log, tool, bg, urlopen

API = "https://api.telegram.org/bot{}/{}"
STATE = {"code": f"{random.randint(0, 999999):06d}", "running": False, "reply": None}


def _call(method, params=None, timeout=35):
    tok = CFG.get("telegram_token", "").strip()
    if not tok:
        raise RuntimeError("no telegram token")
    data = urllib.parse.urlencode(params or {}).encode()
    req = __import__("urllib.request").request.Request(API.format(tok, method), data=data)
    return json.loads(urlopen(req, timeout=timeout).read())


def bot_username():
    """@username of the user's bot (for the one-tap pairing link)."""
    tok = CFG.get("telegram_token", "")
    if not tok:
        return ""
    if STATE.get("bot_for") != tok:
        try:
            STATE["bot"] = _call("getMe", timeout=8)["result"]["username"]
            STATE["bot_for"] = tok
        except Exception:
            return ""
    return STATE.get("bot", "")


def send(text, chat=None):
    chat = chat or CFG.get("telegram_owner")
    if not chat or not CFG.get("telegram_token"):
        return False
    try:
        _call("sendMessage", {"chat_id": chat, "text": text[:4000]}, 15)
        return True
    except Exception:
        log.exception("telegram send")
        return False


def send_photo(jpeg: bytes, caption="", chat=None):
    chat = chat or CFG.get("telegram_owner")
    tok = CFG.get("telegram_token", "")
    b = uuid.uuid4().hex
    body = (f"--{b}\r\nContent-Disposition: form-data; name=\"chat_id\"\r\n\r\n{chat}\r\n"
            f"--{b}\r\nContent-Disposition: form-data; name=\"caption\"\r\n\r\n{caption}\r\n"
            f"--{b}\r\nContent-Disposition: form-data; name=\"photo\"; filename=\"screen.jpg\"\r\nContent-Type: image/jpeg\r\n\r\n").encode() + jpeg + f"\r\n--{b}--\r\n".encode()
    req = __import__("urllib.request").request.Request(API.format(tok, "sendPhoto"), data=body,
                                                      headers={"Content-Type": f"multipart/form-data; boundary={b}"})
    urlopen(req, timeout=30).read()


def _ask_ocean(text, timeout=60):
    """Forward a phone message to OCEAN and collect what she answers (text transcript)."""
    done, parts = threading.Event(), []

    def on(k, d):
        if k == "ai_text":
            parts.append(d.get("text", ""))
        elif k == "ai_doc":
            parts.append("\n" + d.get("text", "")[:1500])
        elif k == "turn_end" and parts:
            done.set()
    bus.subscribe(on)
    bus.emit("phone_ask", text=f"(Message from the user's phone via Telegram — act on it, reply briefly in text-friendly words): {text}")
    done.wait(timeout)
    bus._subs.remove(on)
    return "".join(parts).strip() or "✅ Done (no spoken reply)."


HELP = ("📱 OCEAN — phone se laptop control\n\n"
        "🖥️ LIVE SCREEN REMOTE (phone + laptop same Wi-Fi):\n"
        "/remote — link + PIN milega. Usse phone par laptop ki live screen: tap = click, "
        "long-press = right-click, swipe = scroll, typing, Enter/Win/Alt+Tab, volume, OCEAN ko command.\n"
        "/remote off — band karo (30 min idle par khud band)\n\n"
        "⚡ QUICK COMMANDS (kahin se bhi, mobile data par bhi):\n"
        "/screen — screenshot · /status — battery/CPU · /lock — Face ID lock\n"
        "/vol 50 | up | down | mute · /bright 70 | up | down\n"
        "/play · /next · /prev · /stopmedia\n"
        "/open <app> · /close <app> · /url <site> · /yt <song>\n"
        "/sleep · /shutdown yes · /restart yes · /cancel\n\n"
        "💬 Ya bas normal likho — OCEAN khud kar degi (e.g. 'internet speed batao', 'Downloads saaf karo').")
REMOTE = {"/vol", "/volume", "/bright", "/brightness", "/play", "/pause", "/next", "/prev", "/stopmedia",
          "/open", "/close", "/url", "/yt", "/sleep", "/shutdown", "/restart", "/cancel", "/remote"}


def _remote(text):
    """Direct remote-control commands from the paired phone (fast, no AI round-trip)."""
    from . import system, apps
    cmd, _, arg = text.partition(" ")
    cmd, arg = cmd.lower(), arg.strip()
    if cmd == "/remote":
        from . import remote
        if arg.lower() in ("off", "stop", "band"):
            remote.remote_control(False)
            return "📴 Live screen remote band."
        r = remote.remote_control(True, _notify=False)       # the reply below already carries link + PIN
        if r.get("error"):
            return "⚠️ " + r["error"]
        return (f"🖥️ Live screen remote ON\n\n1) Phone ko laptop wale Wi-Fi se jodo (mobile data OFF)\n"
                f"2) Ye link kholo: {r['url']}\n3) PIN: {r['pin']}\n\n"
                "Tap = click · long-press = right-click · swipe = scroll · neeche typing aur OCEAN ko command ka box.\n"
                "Band: /remote off")
    step = {"up": 10, "+": 10, "down": -10, "-": -10}
    if cmd in ("/vol", "/volume"):
        if arg in ("mute", "unmute"):
            r = system.set_volume(mute=arg == "mute")
        elif arg in step:
            r = system.set_volume(change=step[arg])
        elif arg.isdigit():
            r = system.set_volume(level=int(arg))
        else:
            r = system.set_volume()
        return f"🔊 Volume {r['volume']}%{' (muted)' if r['muted'] else ''}"
    if cmd in ("/bright", "/brightness"):
        r = system.set_brightness(level=int(arg)) if arg.isdigit() else system.set_brightness(change=step.get(arg, 0))
        return f"🔆 Brightness {r['brightness']}%"
    media = {"/play": "play_pause", "/pause": "play_pause", "/next": "next", "/prev": "previous", "/stopmedia": "stop"}
    if cmd in media:
        system.media_control(media[cmd])
        return f"🎵 {media[cmd].replace('_', '/')}"
    if cmd in ("/open", "/close", "/url", "/yt"):
        if not arg:
            return f"Usage: {cmd} <name>"
        fn = {"/open": apps.open_app, "/close": apps.close_app, "/url": apps.open_url, "/yt": apps.play_youtube}[cmd]
        r = fn(arg)
        return ("⚠️ " + str(r["error"])) if isinstance(r, dict) and r.get("error") else f"✅ {cmd[1:]}: {arg}"
    if cmd == "/sleep":
        bg(system.power, "sleep")
        return "😴 Laptop going to sleep."
    if cmd == "/cancel":
        system.power("cancel_shutdown")
        return "✋ Cancelled."
    if cmd in ("/shutdown", "/restart"):
        action = cmd[1:]
        if arg.lower() != "yes":
            return f"⚠️ Sure? Send  {cmd} yes  to {action} the laptop (it happens after 15 s; /cancel to abort)."
        system.power(action, confirmed=True)
        return f"⏻ {action.title()} in 15 s. Send /cancel to stop it."
    return HELP


def _handle(msg):
    chat = msg["chat"]["id"]
    text = (msg.get("text") or "").strip()
    owner = CFG.get("telegram_owner")
    if not owner:
        if (text.startswith("/pair") or text.startswith("/start")) and text.split()[-1] == STATE["code"]:
            cfg_save(telegram_owner=chat)
            send("🔗 Paired! I'm OCEAN. Send me anything — /help shows all remote-control commands.", chat)
            bus.emit("toast", text="📱 Phone paired with OCEAN")
        else:
            send("🔒 Send  /pair <code>  — the code is shown in OCEAN Settings on the laptop.", chat)
        return
    if chat != owner:
        log.warning("telegram: ignored message from another chat")
        return
    if text in ("/start", "/help"):
        send(HELP)
    elif text.split()[0].lower() in REMOTE:
        try:
            send(_remote(text))
        except Exception as e:
            log.exception("remote command")
            send(f"⚠️ {text.split()[0]} failed: {str(e)[:200]}")
    elif text == "/status":
        from .system import snapshot
        s = snapshot()
        send(f"💻 CPU {s['cpu']:.0f}% · RAM {s['ram']:.0f}% · Battery {s['battery']}% {'⚡' if s['plugged'] else ''} · Disk {s['disk']:.0f}%")
    elif text == "/screen":
        from .computer import screenshot
        send_photo(screenshot(1280, 70)[0], "🖥 Laptop screen")
    elif text == "/lock":
        import ctypes
        ctypes.windll.user32.LockWorkStation()
        send("🔒 Laptop locked.")
    elif text:
        send("⏳ " + _ask_ocean(text)[:3500])


def poll():
    STATE["running"] = True
    offset = 0
    while True:
        if not CFG.get("telegram_token"):
            time.sleep(5)
            continue
        try:
            r = _call("getUpdates", {"timeout": 25, "offset": offset})
            for u in r.get("result", []):
                offset = u["update_id"] + 1
                if "message" in u:
                    bg(_handle, u["message"])
        except Exception as e:
            log.warning("telegram poll: %s", str(e)[:120])
            time.sleep(8)


def start():
    bus.subscribe(lambda k, d: send(d.get("text", "")) if k == "phone_alert" else None)
    bg(poll)


@tool("Send a message / alert to the user's phone (Telegram) — e.g. when a long task finishes or they ask "
      "'phone pe bhej do'.", text=("str", "Message"))
def phone_message(text: str):
    if not CFG.get("telegram_owner"):
        return {"error": "Phone isn't paired yet. Settings → Phone: paste a Telegram bot token, then send /pair <code> from the phone."}
    return {"sent": send(text)}
