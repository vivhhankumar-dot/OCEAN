"""Instagram DMs through instagram.com in the owner's browser (where they are already logged in) — free, no API:
open the inbox, read what's on it, open a person's chat and send a message (only after the owner's yes)."""
import time

from ..core import tool, log
from . import uia
from .apps import open_url
from .computer import click

import pyautogui
pyautogui.FAILSAFE = False


def _browser():
    import ctypes
    return ctypes.windll.user32.GetForegroundWindow()


def _paste(text):
    from .system import clipboard
    clipboard(text)
    pyautogui.hotkey("ctrl", "v")


@tool("Instagram: open the Direct Messages inbox in the browser and read who messaged (uses the screen).")
def instagram_inbox():
    open_url("https://www.instagram.com/direct/inbox/")
    time.sleep(5)
    from .computer import look_at_screen
    r = look_at_screen("This is the Instagram Direct inbox. List each conversation: name, last message preview, "
                       "time, and whether it is unread (bold / blue dot). Short.")
    return {"inbox": r.get("answer", r)}


@tool("Instagram: send a DM to a username. FIRST tell the owner the exact username and message and get a yes, then "
      "call with confirmed=true.",
      username=("str", "Instagram username (without @)"), message=("str", "Message text"),
      confirmed=("bool", "true only after the owner said yes"))
def instagram_send(username: str, message: str, confirmed: bool):
    u = username.strip().lstrip("@")
    if not confirmed:
        return {"needs_confirmation": {"to": "@" + u, "message": message}}
    open_url(f"https://ig.me/m/{u}")
    box = None
    for _ in range(14):                                  # wait for the chat to load
        time.sleep(1)
        try:
            h = uia.find("Message", _browser())
            if h and "message" in h[0].lower():
                box = h
                break
        except Exception:
            pass
    if not box:
        return {"error": "Instagram chat didn't open (is the browser logged in to Instagram?)"}
    x, y = box[1]
    click(x, y)
    time.sleep(0.3)
    _paste(message)
    time.sleep(0.3)
    pyautogui.press("enter")
    log.info("instagram: sent a DM")
    return {"sent": True, "to": "@" + u}


@tool("Instagram: open someone's DM chat in the browser and read the latest messages (uses the screen).",
      username=("str", "Instagram username (without @)"))
def instagram_read(username: str):
    open_url(f"https://ig.me/m/{username.strip().lstrip('@')}")
    time.sleep(6)
    from .computer import look_at_screen
    r = look_at_screen("This is an Instagram DM chat. Write out the latest messages in order, who said each "
                       "(me / them), with times if visible.")
    return {"chat": username, "messages": r.get("answer", r)}
