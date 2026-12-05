"""WhatsApp messages (free): drives the WhatsApp Desktop app, or WhatsApp Web in the browser as a fallback.
Finds the contact (saved number → deep link, otherwise the app's own chat search), restores / un-hides / waits for
the window when it is minimised, off-screen or busy, pastes the text and then LOOKS at the chat to make sure it
really went out (ticks), pressing Send again only if the text is still sitting in the box. Always needs the user's
yes first (confirmed=true)."""
import ctypes
import difflib
import json
import os
import re
import time
import urllib.parse
from ctypes import wintypes

from ..config import CFG, save as cfg_save
from ..core import tool, log

U = ctypes.windll.user32
_ASKED = {}                      # (contact, message) -> time OCEAN read it back to the owner
BROWSERS = ("chrome", "msedge", "brave", "firefox", "opera", "vivaldi")


# ------------------------------------------------------------------ contacts
def _contacts() -> dict:
    c = CFG.get("whatsapp_contacts") or {}
    return c if isinstance(c, dict) else {}


def _phone(s: str):
    """Digits with country code (default from CFG 'whatsapp_country_code', 91) or None if it isn't a number."""
    d = re.sub(r"\D", "", s or "")
    if len(d) < 8 or re.search(r"[A-Za-z]", s or ""):
        return None
    d = d.lstrip("0") if not (s or "").strip().startswith("+") else d
    if len(d) == 10:
        d = str(CFG.get("whatsapp_country_code", "91")) + d
    return d


def _saved(name: str):
    """(saved name, phone) for a spoken name — exact, partial or fuzzy — or (None, None)."""
    c = {k.lower(): (k, v) for k, v in _contacts().items()}
    n = name.lower().strip()
    if n in c:
        return c[n]
    part = [k for k in c if n in k or k in n]
    if len(part) == 1:
        return c[part[0]]
    close = difflib.get_close_matches(n, list(c), n=1, cutoff=0.75)
    return c[close[0]] if close else (None, None)


# ------------------------------------------------------------------ window handling
def _proc_name(h):
    pid = wintypes.DWORD()
    U.GetWindowThreadProcessId(h, ctypes.byref(pid))
    try:
        import psutil
        return psutil.Process(pid.value).name().lower()
    except Exception:
        return ""


def _title(h):
    n = U.GetWindowTextLengthW(h)
    b = ctypes.create_unicode_buffer(n + 1)
    U.GetWindowTextW(h, b, n + 1)
    return b.value


def _find_window(kind=None):
    """(hwnd, 'app'|'web') of a WhatsApp window — visible OR minimised/hidden-to-tray — or (None, None)."""
    found = []

    def cb(h, _):
        t = _title(h)
        if "whatsapp" in t.lower():
            p = _proc_name(h)
            if "whatsapp" in p:
                found.append((0 if U.IsWindowVisible(h) else 1, h, "app"))
            elif any(b in p for b in BROWSERS) and U.IsWindowVisible(h):
                found.append((2, h, "web"))
        return True
    U.EnumWindows(ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)(cb), 0)
    found = sorted(f for f in found if kind is None or f[2] == kind)
    return (found[0][1], found[0][2]) if found else (None, None)


def _wait_responsive(h, secs=12):
    """False if the window stays frozen ('Not responding') for secs."""
    end = time.time() + secs
    while time.time() < end:
        if not U.IsHungAppWindow(h):
            return True
        time.sleep(0.5)
    return not U.IsHungAppWindow(h)


def _bring(h):
    """Restore / show / move on-screen / focus. True when it is really the foreground window."""
    for attempt in range(4):
        if U.IsIconic(h) or not U.IsWindowVisible(h):
            U.ShowWindow(h, 9)                           # SW_RESTORE (also un-hides from tray)
        r = wintypes.RECT()
        U.GetWindowRect(h, ctypes.byref(r))
        sw, sh = U.GetSystemMetrics(0), U.GetSystemMetrics(1)
        if r.right - r.left < 500 or r.bottom - r.top < 400 or r.left < -50 or r.top < -50 \
                or r.right > sw + 50 or r.bottom > sh + 50:
            U.ShowWindow(h, 3)                           # partly off-screen / tiny → maximise
        from . import uia
        if uia.force_front(h, tries=2):
            _BR["h"] = h
            return True
    return U.GetForegroundWindow() == h


def _app_installed():
    import winreg
    try:
        winreg.CloseKey(winreg.OpenKey(winreg.HKEY_CLASSES_ROOT, "whatsapp"))
        return True
    except OSError:
        return False


def _open(uri_app=None, url_web=None, prefer="app", wait=25):
    """Launch WhatsApp (optionally with a deep link) and wait for its window. Returns (hwnd, kind)."""
    kind = "app" if prefer == "app" and _app_installed() else "web"
    try:
        if kind == "app":
            os.startfile(uri_app or "whatsapp:")
        else:
            from .apps import open_in_browser
            open_in_browser(url_web or "https://web.whatsapp.com/")
    except OSError:
        if kind == "app":
            return _open(uri_app, url_web, "web", wait)
        raise
    end = time.time() + wait
    while time.time() < end:
        h, k = _find_window(kind)
        if h:
            return h, k
        time.sleep(0.6)
    return None, None


# ------------------------------------------------------------------ keyboard / screen helpers
_BR = {"h": None}


def _guard():
    """Never type into the wrong app: make sure WhatsApp is in front before every key press."""
    h = _BR.get("h")
    if not h:
        return
    if U.GetForegroundWindow() != h:
        from . import uia
        if not uia.force_front(h, tries=3):
            raise RuntimeError("WhatsApp lost focus (another window is in front) — stopped so nothing is typed "
                               "into the wrong app")


def _keys(*k):
    _guard()
    import pyautogui
    pyautogui.FAILSAFE = False
    pyautogui.hotkey(*k) if len(k) > 1 else pyautogui.press(k[0])
    time.sleep(0.12)


def _set_clip(text):
    """Put Unicode text on the Windows clipboard directly (instant; no PowerShell)."""
    k, u = ctypes.windll.kernel32, ctypes.windll.user32
    k.GlobalAlloc.restype = ctypes.c_void_p
    k.GlobalLock.restype = ctypes.c_void_p
    k.GlobalLock.argtypes = [ctypes.c_void_p]
    k.GlobalUnlock.argtypes = [ctypes.c_void_p]
    u.SetClipboardData.argtypes = [ctypes.c_uint, ctypes.c_void_p]
    data = (text + "\0").encode("utf-16-le")
    for _ in range(10):
        if u.OpenClipboard(None):
            break
        time.sleep(0.05)
    else:
        raise RuntimeError("clipboard busy")
    try:
        u.EmptyClipboard()
        hmem = k.GlobalAlloc(0x0002, len(data))
        ptr = k.GlobalLock(hmem)
        ctypes.memmove(ptr, data, len(data))
        k.GlobalUnlock(hmem)
        u.SetClipboardData(13, hmem)                       # CF_UNICODETEXT
    finally:
        u.CloseClipboard()


def _paste(text):
    try:
        _set_clip(text)
    except Exception:
        from .system import clipboard
        clipboard(text)
    time.sleep(0.1)
    _keys("ctrl", "v")


def _ask_screen(prompt):
    from .computer import screenshot, _vision
    jpeg, *_ = screenshot(1600, 80)
    txt = _vision(prompt, jpeg, json_out=True)
    m = re.search(r"\{.*\}", txt or "", re.S)
    try:
        d = json.loads(m.group(0)) if m else {}
        return d if isinstance(d, dict) else {}
    except Exception:
        return {}


def _state(contact, message):
    return _ask_screen(
        "This is a WhatsApp window. Return JSON: {\"chat_open\": true/false, \"chat_name\": \"name shown at the "
        "top of the open chat\", \"compose_text\": \"text currently typed in the message box (empty if none)\", "
        "\"last_outgoing\": \"text of the newest message I sent (green/right side bubble)\", "
        "\"status\": \"read|delivered|sent|pending|failed|none\"} — status from the ticks next to that newest sent "
        "message: two blue ticks=read, two grey=delivered, one grey=sent, clock=pending, red/exclamation=failed. "
        f"I am trying to send to \"{contact}\" the message: \"{message[:300]}\".")


def _same(a, b):
    a, b = re.sub(r"\s+", " ", (a or "").lower()).strip(), re.sub(r"\s+", " ", (b or "").lower()).strip()
    return bool(a and b) and (a in b or b in a or difflib.SequenceMatcher(None, a[:200], b[:200]).ratio() > 0.75)


def _click_compose(h):
    """Put the cursor in the message box (UI Automation first, then vision)."""
    if _COMPOSE["xy"] and time.time() - _COMPOSE["t"] < 20:      # found while checking the chat: no new scan
        from .computer import click
        click(*_COMPOSE["xy"])
        _COMPOSE["xy"] = None
        return True
    try:
        from . import uia
        for name, ct, (l, t, r, b), el in uia.elements(h, [uia.CT["edit"]]):
            nm = name.lower()
            if "message" in nm or "type" in nm or "likh" in nm:
                from .computer import click
                click((l + r) // 2, (t + b) // 2)
                return True
    except Exception as e:
        log.debug("wa compose uia: %s", e)
    try:
        from .computer import locate, click
        hit = locate("the 'Type a message' text box at the bottom of the WhatsApp chat")
        if hit:
            click(hit[0], hit[1])
            return True
    except Exception as e:
        log.debug("wa compose vision: %s", e)
    return False


def _right_pane(h):
    """Names of things in the open-chat area (right of the chat list) via UI Automation."""
    from . import uia
    win = wintypes.RECT()
    U.GetWindowRect(h, ctypes.byref(win))
    cut = win.left + 470
    kinds = [uia.CT["listitem"], uia.CT["dataitem"], uia.CT["button"], uia.CT["edit"], 50020]
    return [(nm, ct) for nm, ct, (l, t, r, b), el in uia.elements(h, kinds) if l >= cut and nm.strip()]


_COMPOSE = {"xy": None, "t": 0.0}


def _chat_open_uia(h, name):
    try:
        from . import uia
        win = wintypes.RECT()
        U.GetWindowRect(h, ctypes.byref(win))
        cut = win.left + 300
        box, named = None, False
        for nm, ct, (l, t, r, b), el in uia.elements(h, [uia.CT["button"], uia.CT["edit"], 50020]):
            if l < cut or not nm.strip():
                continue
            low = nm.lower()
            if ct == 50004 and ("message" in low or "type" in low):
                box = ((l + r) // 2, (t + b) // 2)
            elif len(nm) < 80 and _same(name, nm):
                named = True
        if box:
            _COMPOSE.update(xy=box, t=time.time())
        return bool(box and named)
    except Exception as e:
        log.debug("wa chat uia: %s", e)
        return False


def _own_bubbles(h):
    """Number of my own message bubbles ('You:' groups) currently loaded in the open chat."""
    try:
        from . import uia
        return len({r for nm, ct, r, el in uia.elements(h, [50026]) if nm.strip() == "You:"})
    except Exception:
        return -1


def _sent_uia(h, message):
    """Status of our message if it shows in the open chat (UI Automation), else None."""
    try:
        key = re.sub(r"\s+", " ", message).strip()[:40].lower()
        for nm, ct in reversed(_right_pane(h)):
            low = re.sub(r"\s+", " ", nm).lower()
            if key and key in low:
                for st in ("read", "delivered", "sent", "pending"):
                    if st in low:
                        return st
                return "sent"
    except Exception as e:
        log.debug("wa verify uia: %s", e)
    return None


def _open_chat_by_search(h, kind, name):
    """Use WhatsApp's own chat search to open `name`. True when a matching chat seems open."""
    _keys("escape")
    if kind == "app":
        _keys("ctrl", "f")
    else:
        _keys("ctrl", "alt", "/")
    time.sleep(0.4)
    _keys("ctrl", "a")
    _paste(name)
    time.sleep(1.8)                                       # results list fills in
    clicked = False
    try:                                                  # 1) real list items via UI Automation
        from . import uia
        best, score = None, 0.0
        win = wintypes.RECT()
        U.GetWindowRect(h, ctypes.byref(win))
        for nm, ct, (l, t, r, b), el in uia.elements(h, [uia.CT["listitem"], uia.CT["dataitem"]]):
            low = nm.lower()
            if name.lower() in low and t > win.top + 100 and l < (win.left + win.right) // 2:
                s = 1.0 - min(len(low), 300) / 600
                if s > score:
                    best, score = ((l + r) // 2, (t + b) // 2), s
        if best:
            from .computer import click
            click(*best)
            clicked = True
            if kind == "app":
                pass
    except Exception as e:
        log.debug("wa search uia: %s", e)
    if not clicked and len(name) > 4:                     # 1b) spelling slip ("Jon" vs "John"): search a
        try:                                              #     short prefix and pick the closest-sounding chat
            from . import uia
            _keys("ctrl", "a")
            _paste(name[:4])
            time.sleep(1.6)
            win = wintypes.RECT()
            U.GetWindowRect(h, ctypes.byref(win))
            best, score = None, 0.0
            for nm, ct, (l, t, r, b), el in uia.elements(h, [uia.CT["listitem"], uia.CT["dataitem"]]):
                if not nm.strip() or t <= win.top + 100 or l >= (win.left + win.right) // 2:
                    continue
                title = re.split(r"\s(?:\d{1,2}:\d{2}|Yesterday|Today|\d{1,2}/\d{1,2}/\d{2,4})|\n", nm)[0]
                title = re.sub(r"[^\w\s]", "", title).replace("You", "").strip().lower()
                sc = difflib.SequenceMatcher(None, name.lower(), title[:len(name) + 4]).ratio()
                if sc > score:
                    best, score = ((l + r) // 2, (t + b) // 2), sc
            if best and score >= 0.72:
                from .computer import click
                click(*best)
                clicked = True
                log.info("whatsapp: fuzzy contact match %.2f", score)
        except Exception as e:
            log.debug("wa fuzzy: %s", e)
    if not clicked:                                       # 2) keyboard: first result
        _keys("down")
        time.sleep(0.2)
        _keys("enter")
    time.sleep(1.2)
    if kind == "app" and (_chat_open_uia(h, name) or (clicked and _chat_open_uia(h, name[:4]))):
        return True
    st = _state(name, "")
    if st.get("chat_open") and _same(name, st.get("chat_name", "")):
        return True
    if not clicked:                                       # 3) vision: click the result that says the name
        from .computer import locate, click
        hit = locate(f"the chat or contact named '{name}' in the WhatsApp search results list on the left")
        if hit:
            click(hit[0], hit[1])
            time.sleep(1.2)
            st = _state(name, "")
            return bool(st.get("chat_open") and _same(name, st.get("chat_name", "")))
    return False


def _verify(contact, message, tries=4):
    """Check the chat after pressing Send. Re-press Send only if the text is still sitting unsent in the box."""
    st, resent = {}, False
    h, kind = _find_window()
    if h and kind == "app":
        for i in range(4):
            time.sleep(1.0 + i * 0.5)
            ui = _sent_uia(h, message)
            if ui:
                return {"delivered": ui in ("delivered", "read"), "status": ui, "chat": contact}
    for i in range(tries):
        time.sleep(1.5 + i)
        st = _state(contact, message)
        if _same(message, st.get("last_outgoing", "")) and st.get("status") in ("sent", "delivered", "read"):
            return {"delivered": st["status"] != "sent", "status": st["status"], "chat": st.get("chat_name")}
        if _same(message, st.get("compose_text", "")) and not resent:   # app was slow: Send never registered
            _keys("enter")
            resent = True
            continue
        if st.get("status") == "failed":
            return {"error": "WhatsApp shows the message as failed (no internet?)", "status": "failed"}
    if _same(message, st.get("last_outgoing", "")):
        return {"delivered": False, "status": st.get("status") or "pending",
                "note": "Message is in the chat but still waiting (clock) — it will go when the internet catches up."}
    return {"error": "Couldn't confirm on screen that the message went out — please glance at WhatsApp.",
            "status": st.get("status") or "unknown"}


def _menu_on_last_own(h):
    """Right-click MY newest message: the lowest 'You:' bubble that is fully on screen (from WhatsApp's own
    message list — no screenshot guessing). Returns (x, y) or None."""
    from . import uia
    from .computer import click
    win = wintypes.RECT()
    U.GetWindowRect(h, ctypes.byref(win))
    own = {}
    for nm, ct, (l, t, r, b), el in uia.elements(h, [50026]):
        if nm.strip() == "You:" and t > win.top + 80 and b < win.bottom - 60 and l > win.left + 200:
            own[(l, t, r, b)] = 1
    if not own:
        return None
    l, t, r, b = max(own, key=lambda q: q[3])
    x, y = r - 30, (t + b) // 2                           # right part of the bubble = the text, not a link/button
    click(x, y, "right")
    time.sleep(1.0)
    return x, y


def _named(h, names):
    """{rect: name} of visible controls whose name is one of `names` (case-insensitive)."""
    from . import uia
    want = {n.lower() for n in names}
    return {r: nm.strip() for nm, ct, r, el in uia.elements(h, [uia.CT["button"], uia.CT["menuitem"], uia.CT["listitem"]])
            if nm.strip().lower() in want}


def _press_new(h, names, before, near=None):
    """Click a control named in `names` that was NOT there in `before` (i.e. it just appeared: menu item / dialog
    button). WhatsApp keeps hidden copies of these buttons around, so only new ones count."""
    from .computer import click
    order = [n.lower() for n in names]
    for _ in range(4):
        new = [(r, nm) for r, nm in _named(h, names).items() if r not in before]
        if new:
            def key(item):
                (l, t, r, b), nm = item
                d = abs((l + r) // 2 - near[0]) + abs((t + b) // 2 - near[1]) if near else 0
                return (order.index(nm.lower()), d)
            (l, t, r, b), nm = sorted(new, key=key)[0]
            click((l + r) // 2, (t + b) // 2)
            return nm
        time.sleep(0.5)
    return None


# ------------------------------------------------------------------ tools
@tool("Send a WhatsApp message (WhatsApp Desktop app, or WhatsApp Web as a fallback). Works with a contact name "
      "(saved WhatsApp contact or chat name) or a phone number. Restores/unhides the window if it is minimised or "
      "busy and checks the ticks afterwards to make sure it really went. FIRST read the contact and exact message "
      "back to the user and get a clear yes; only then call with confirmed=true.",
      contact=("str", "Contact / chat name as in WhatsApp, or a phone number (with or without country code)"),
      message=("str", "Exact message text"),
      confirmed=("bool", "true only after the user approved this exact message and contact"))
def whatsapp_send(contact: str, message: str, confirmed: bool):
    contact, message = (contact or "").strip(), (message or "").strip()
    if not contact or not message:
        return {"error": "Need both a contact and a message"}
    saved_name, number = _saved(contact)
    number = _phone(contact) or (_phone(number) if number else None)
    label = saved_name or contact
    key = label.lower()
    if not confirmed:                                     # the owner's spoken yes (confirmed=true) is enough
        _ASKED[key] = time.time()
        return {"sent": False, "status": "NOT SENT — waiting for the owner's yes",
                "needs_confirmation": {"to": label, "number": number, "message": message},
                "say": f"Do NOT say it was sent. Ask the owner now: '{label} ko ye bhejun: \"{message}\"?' "
                       "When they say yes, call whatsapp_send again with confirmed=true."}
    _ASKED.pop(key, None)

    import pyautogui
    pyautogui.FAILSAFE = False
    try:
        if number:                                        # deep link: opens the exact chat with text pre-filled
            q = urllib.parse.quote(message)
            h, kind = _open(f"whatsapp://send?phone={number}&text={q}",
                            f"https://web.whatsapp.com/send?phone={number}&text={q}")
            if not h:
                return {"error": "WhatsApp didn't open. Is it installed / logged in?"}
            if not _wait_responsive(h):
                log.warning("WhatsApp app not responding — falling back to WhatsApp Web")
                h, kind = _open(None, f"https://web.whatsapp.com/send?phone={number}&text={q}", prefer="web")
                if not h:
                    return {"error": "WhatsApp is frozen and WhatsApp Web didn't open"}
            if not _bring(h):
                return {"error": "Couldn't bring the WhatsApp window to the front"}
            time.sleep(2.5 if kind == "app" else 8)       # chat (or Web page) loads
            st = _state(label, message)
            if not _same(message, st.get("compose_text", "")):   # pre-fill didn't land: type it ourselves
                _click_compose(h)
                _keys("ctrl", "a")
                _paste(message)
                time.sleep(0.3)
        else:                                             # by name: the app's own search
            h, kind = _find_window()
            if not h:
                h, kind = _open()
            if not h:
                return {"error": "WhatsApp didn't open. Is it installed / logged in?"}
            if not _wait_responsive(h):
                return {"error": "WhatsApp is not responding. Try again in a moment, or give me the phone number."}
            if not _bring(h):
                return {"error": "Couldn't bring the WhatsApp window to the front"}
            time.sleep(1.0)
            if not _open_chat_by_search(h, kind, contact):
                return {"error": f"Couldn't find a WhatsApp chat named '{contact}'. Say the exact name as saved in "
                                 "WhatsApp, or give me the number.", "not_found": contact}
            _click_compose(h)
            _paste(message)
            time.sleep(0.3)
        if U.GetForegroundWindow() != h:
            _bring(h)
        before = _own_bubbles(h) if kind == "app" else -1
        _keys("enter")
        res = None
        if before >= 0:
            for i in range(6):
                time.sleep(0.8)
                after = _own_bubbles(h)
                if after > before:
                    res = {"status": "sent", "delivered": False, "chat": label, "checked": "new bubble in chat"}
                    break
        if res is None:
            res = _verify(label, message)
        res.setdefault("to", label)
        res["via"] = "WhatsApp Desktop" if kind == "app" else "WhatsApp Web"
        res["sent"] = "error" not in res
        if not res["sent"]:
            res["status"] = "NOT SENT (or not confirmed) — tell the owner honestly"
        return res
    except Exception as e:
        log.exception("whatsapp_send")
        return {"error": f"WhatsApp send failed: {str(e)[:150]}"}


@tool("Find a WhatsApp contact: checks the numbers saved in OCEAN and searches the WhatsApp app's chat list, so you "
      "can confirm the right person before sending.",
      name=("str", "Name (or part of it) to look for"))
def whatsapp_find_contact(name: str):
    name = (name or "").strip()
    saved = {k: v for k, v in _contacts().items() if name.lower() in k.lower()}
    sn, sp = _saved(name)
    if sn:
        saved[sn] = sp
    found_in_app = []
    try:
        h, kind = _find_window()
        if not h:
            h, kind = _open()
        if h and _wait_responsive(h, 6) and _bring(h):
            time.sleep(0.6)
            _keys("escape")
            if kind == "app":
                _keys("ctrl", "f")
            else:
                _keys("ctrl", "alt", "/")
            time.sleep(0.4)
            _keys("ctrl", "a")
            _paste(name)
            time.sleep(1.8)
            d = _ask_screen("This is WhatsApp with a chat search. Return JSON {\"results\": [\"chat/contact names "
                            "shown in the search results list, top to bottom\"]} (max 10).")
            found_in_app = [str(x) for x in (d.get("results") or [])][:10]
            _keys("escape")
    except Exception as e:
        log.warning("wa find: %s", str(e)[:120])
    if not saved and not found_in_app:
        return {"error": f"No WhatsApp contact like '{name}' found"}
    return {"saved_in_ocean": saved, "in_whatsapp": found_in_app}


@tool("Save a WhatsApp contact's phone number in OCEAN so messages to that name go straight to the right chat. "
      "Only when the user asks / says yes (confirmed=true).",
      name=("str", "Contact name"), phone=("str", "Phone number"),
      confirmed=("bool", "true only after the user said yes to saving it"))
def whatsapp_save_contact(name: str, phone: str, confirmed: bool):
    num = _phone(phone)
    if not num:
        return {"error": f"'{phone}' doesn't look like a phone number"}
    if not confirmed:
        return {"needs_confirmation": {"name": name, "number": num}}
    c = dict(_contacts())
    c[name.strip()] = num
    cfg_save(whatsapp_contacts=c)
    return {"saved": name.strip(), "number": num}


@tool("WhatsApp: delete my LAST sent message in a chat (for everyone). FIRST tell the owner which chat and get a yes, "
      "then confirmed=true. Only the newest message I sent.",
      contact=("str", "Contact / chat name"), confirmed=("bool", "true only after the owner said yes"),
      for_everyone=("bool", "true = delete for everyone (default), false = delete for me", False))
def whatsapp_delete_last(contact: str, confirmed: bool, for_everyone: bool = True):
    if not confirmed:
        return {"done": False, "needs_confirmation": f"Delete your last message in '{contact}'?"}
    h, kind = _find_window()
    if not h:
        h, kind = _open()
    if not h or not _bring(h):
        return {"error": "WhatsApp didn't open"}
    if not _open_chat_by_search(h, kind, contact):
        return {"error": f"Couldn't open the chat '{contact}'", "done": False}
    pre = _named(h, ["Delete"])
    at = _menu_on_last_own(h)
    if not at:
        return {"error": "Couldn't find your last message on screen", "done": False}
    pre_dlg = _named(h, ["Delete for everyone", "Delete for me"])
    if not _press_new(h, ["Delete"], pre, near=at):
        _keys("escape")
        return {"error": "WhatsApp's menu had no Delete option", "done": False}
    time.sleep(0.8)
    note = ""
    pick = _press_new(h, ["Delete for everyone"] if for_everyone else ["Delete for me"], pre_dlg)
    if not pick and for_everyone:
        pick = _press_new(h, ["Delete for me"], pre_dlg)
        note = ("WhatsApp only allowed 'Delete for me' (the message hadn't gone out yet, or is too old) — it is "
                "removed from your phone/laptop only.")
    if not pick:
        _keys("escape")
        return {"error": "Delete confirmation button not found", "done": False}
    return {"done": True, "deleted": pick, "chat": contact, "note": note}


@tool("WhatsApp: edit my LAST sent message in a chat (WhatsApp allows edits for ~15 minutes). FIRST read the new text "
      "to the owner and get a yes, then confirmed=true.",
      contact=("str", "Contact / chat name"), new_text=("str", "The corrected message"),
      confirmed=("bool", "true only after the owner said yes"))
def whatsapp_edit_last(contact: str, new_text: str, confirmed: bool):
    if not confirmed:
        return {"done": False, "needs_confirmation": {"chat": contact, "new_text": new_text}}
    h, kind = _find_window()
    if not h:
        h, kind = _open()
    if not h or not _bring(h):
        return {"error": "WhatsApp didn't open"}
    if not _open_chat_by_search(h, kind, contact):
        return {"error": f"Couldn't open the chat '{contact}'", "done": False}
    pre = _named(h, ["Edit"])
    at = _menu_on_last_own(h)
    if not at:
        return {"error": "Couldn't find your last message on screen", "done": False}
    if not _press_new(h, ["Edit"], pre, near=at):
        _keys("escape")
        return {"error": "No Edit option (WhatsApp allows editing only ~15 minutes after a message was sent)",
                "done": False}
    time.sleep(0.8)
    _keys("ctrl", "a")
    _paste(new_text)
    time.sleep(0.3)
    _keys("enter")
    return {"done": True, "edited_to": new_text, "chat": contact}
