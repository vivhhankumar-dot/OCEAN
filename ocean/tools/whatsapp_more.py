"""WhatsApp reading tools (adds to whatsapp.py, which sends): unread chats, read a chat, Status updates — through the
installed WhatsApp Desktop app with Windows UI Automation (free, nothing leaves the laptop except what OCEAN says)."""
import ctypes
import re
import subprocess
import time

from ..core import tool, log
from . import uia
from .computer import click
import pyautogui
pyautogui.FAILSAFE = False

U = ctypes.windll.user32


def _hwnd():
    return U.FindWindowW(None, "WhatsApp")


def _open():
    h = _hwnd()
    if not h:
        subprocess.Popen(["cmd", "/c", "start", "", "whatsapp:"], creationflags=0x08000000)
        for _ in range(30):
            time.sleep(0.5)
            h = _hwnd()
            if h:
                break
    if not h:
        raise RuntimeError("WhatsApp didn't open — is WhatsApp Desktop installed and logged in?")
    from .apps import _focus
    _focus(h)
    time.sleep(0.6)
    return h


def _left(h):
    import ctypes.wintypes as wt
    r = wt.RECT()
    U.GetWindowRect(h, ctypes.byref(r))
    return r.left


def _els(h, kinds=("button", "edit", "listitem")):
    for _ in range(3):
        e = uia.elements(h, [uia.CT[k] for k in kinds])
        if len(e) > 5:
            return e
        time.sleep(0.6)
    return e


def _paste(text):
    from .system import clipboard
    import pyautogui
    clipboard(text)
    pyautogui.hotkey("ctrl", "v")


def _search(h, name):
    import pyautogui
    box = next((e for e in _els(h, ("edit",)) if e[0].lower().startswith("search")), None)
    if not box:
        raise RuntimeError("WhatsApp search box not found")
    l, t, r, b = box[2]
    click((l + r) // 2, (t + b) // 2)
    time.sleep(0.2)
    pyautogui.hotkey("ctrl", "a")
    pyautogui.press("backspace")
    _paste(name)
    time.sleep(1.4)
    left = box[2][2] + 40                                  # (absolute screen x of the search box's right edge)                                  # results sit in the chat list column
    items = [e for e in _els(h, ("listitem", "dataitem")) if e[2][0] < left and e[2][2] - e[2][0] > 250 and e[0].strip()]
    want = name.lower().split()
    scored, seen_t = [], set()
    for e in items:
        title = re.split(r"\s(?:\d{1,2}:\d{2}|Yesterday|Today|\d{1,2}/\d{1,2}/\d{2,4})", e[0].split("\n")[0])[0].strip()
        if title.lower() in seen_t:
            continue
        seen_t.add(title.lower())
        nm = e[0].lower()
        hit = sum(1 for w in want if w in nm)
        if hit:
            scored.append((hit + (1 if title.lower() == name.lower() else 0), title, e))
    scored.sort(key=lambda x: -x[0])
    return scored


def _clear_search(h):
    import pyautogui
    pyautogui.press("esc")


def _message_box(h):
    for e in _els(h, ("edit",)):
        n = e[0].lower()
        if n.startswith("type a message") or n.startswith("type a") or "message" in n and not n.startswith("search"):
            return e
    return None


def _open_chat(name):
    h = _open()
    res = _search(h, name)
    if not res:
        _clear_search(h)
        return h, None, []
    top = res[0]
    names = [r[1] for r in res[:5]]
    exact = [r for r in res if r[1].lower() == name.lower()]
    if len(res) > 1 and not exact and res[0][0] == res[1][0]:
        return h, None, names                           # ambiguous: ask the owner which one
    pick = exact[0] if exact else top
    l, t, r, b = pick[2][2]
    click((l + r) // 2, (t + b) // 2)
    time.sleep(1.0)
    return h, pick[1], names


@tool("WhatsApp: list chats with unread messages (name, last message, time, unread count).",
      limit=("int", "How many (default 10)", False))
def whatsapp_unread(limit: int = 10):
    h = _open()
    els = _els(h, ("button", "listitem"))
    btn = next((e for e in els if e[0].lower().startswith("unread")), None)
    if btn:
        l, t, r, b = btn[2]
        click((l + r) // 2, (t + b) // 2)
        time.sleep(1.0)
    left = _left(h) + 470
    items = [e for e in _els(h, ("listitem", "dataitem")) if e[2][0] < left and e[2][2] - e[2][0] > 250 and e[0].strip()]
    out, seen = [], set()
    for e in items:
        txt = re.sub(r"\s+", " ", e[0]).strip()
        if txt in seen:
            continue
        seen.add(txt)
        out.append(txt[:220])
    allb = next((e for e in _els(h, ("button",)) if e[0] == "All"), None)
    if allb:
        l, t, r, b = allb[2]
        click((l + r) // 2, (t + b) // 2)
    return {"unread_chats": out[:int(limit)], "unread_badge": btn[0] if btn else ""}


@tool("WhatsApp: open a chat and read its latest messages (to summarise or to reply).",
      contact=("str", "Contact or group name"), limit=("int", "How many recent messages (default 15)", False))
def whatsapp_read(contact: str, limit: int = 15):
    from . import whatsapp as wa
    h, kind = wa._find_window()
    if not h:
        h, kind = wa._open()
    if not h or not wa._bring(h):
        return {"error": "WhatsApp didn't open"}
    if not wa._open_chat_by_search(h, kind, contact):
        return {"error": f"Couldn't open the chat '{contact}'. Say the exact saved name."}
    time.sleep(0.8)
    from .computer import look_at_screen
    r = look_at_screen(f"This is the open WhatsApp chat with {contact}. Write out the last {int(limit)} messages in "
                       "order, oldest first, one per line as 'Me: …' or 'Them: …' with the time if shown. Include "
                       "voice notes / photos as [voice note] / [photo]. Only what is visible.")
    return {"chat": contact, "messages": r.get("answer", r)}


@tool("WhatsApp: see who posted Status updates (recent and viewed). To actually look at one, call with open=name, "
      "then use look_at_screen to describe it.",
      open=("str", "Optional: name whose status to open and view", False))
def whatsapp_status(open: str = ""):
    h = _open()
    st = next((e for e in _els(h, ("button",)) if e[0] == "Status"), None)
    if not st:
        return {"error": "Status tab not found"}
    l, t, r, b = st[2]
    click((l + r) // 2, (t + b) // 2)
    time.sleep(1.2)
    L = _left(h)
    items = [e for e in _els(h, ("listitem", "dataitem", "button")) if L + 60 < e[2][0] < L + 470 and e[0].strip()]
    names = []
    for e in items:
        t = re.sub(r"\s+", " ", e[0]).strip()
        if t not in names and t.lower() not in ("status", "add status", "menu"):
            names.append(t[:120])
    if open:
        hit = next((e for e in items if open.lower() in e[0].lower()), None)
        if hit:
            l, t, r, b = hit[2]
            click((l + r) // 2, (t + b) // 2)
            return {"opened": hit[0][:80], "say": "Now call look_at_screen to see and describe the status."}
        return {"error": f"No status from '{open}'", "updates": names[:20]}
    return {"updates": names[:25]}
