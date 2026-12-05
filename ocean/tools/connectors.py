"""OCEAN Connectors — plug any MCP server into OCEAN (ElevenLabs, GitHub, Notion, web
fetch, browsers, DeepWiki…). Saved in ~/.ocean/connectors.json:

  {"elevenlabs": {"type": "stdio", "command": "uvx", "args": ["elevenlabs-mcp"], "env": {"ELEVENLABS_API_KEY": "..."}},
   "deepwiki":   {"type": "http",  "url": "https://mcp.deepwiki.com/mcp", "headers": {}}}

Keys are typed by the OWNER into that file (OCEAN opens it in Notepad) — OCEAN never types or says keys.
OCEAN uses a connector with connector_tools (what it can do) + connector_call (do it).
"""
import asyncio
import json
import os
import shutil
from pathlib import Path

from ..config import DATA_DIR
from ..core import tool, log

FILE = DATA_DIR / "connectors.json"
KEY_HINT = "PASTE_YOUR_KEY_HERE"

# Ready-made connectors (name -> config). {KEY} = the owner pastes his key in connectors.json.
PRESETS = {
    "elevenlabs": {"type": "stdio", "command": "uvx", "args": ["elevenlabs-mcp"],
                   "env": {"ELEVENLABS_API_KEY": KEY_HINT}, "about": "ElevenLabs voices, text-to-speech, sound effects, voice clone"},
    "fetch": {"type": "stdio", "command": "uvx", "args": ["mcp-server-fetch"], "about": "read any web page as clean text (free)"},
    "deepwiki": {"type": "http", "url": "https://mcp.deepwiki.com/mcp", "about": "ask questions about any GitHub repo (free)"},
    "playwright": {"type": "stdio", "command": "npx", "args": ["-y", "@playwright/mcp@latest"], "about": "browser automation (free)"},
    "filesystem": {"type": "stdio", "command": "npx", "args": ["-y", "@modelcontextprotocol/server-filesystem",
                   str(Path.home() / "OneDrive" / "Desktop")], "about": "read/write files on the Desktop"},
    "memory": {"type": "stdio", "command": "npx", "args": ["-y", "@modelcontextprotocol/server-memory"],
               "about": "knowledge-graph memory (free)"},
    "time": {"type": "stdio", "command": "uvx", "args": ["mcp-server-time"], "about": "time zones (free)"},
    "github": {"type": "http", "url": "https://api.githubcopilot.com/mcp/",
               "headers": {"Authorization": "Bearer " + KEY_HINT}, "about": "GitHub repos/issues/PRs (needs a GitHub token)"},
    "notion": {"type": "http", "url": "https://mcp.notion.com/mcp", "headers": {"Authorization": "Bearer " + KEY_HINT},
               "about": "Notion pages/databases (needs a Notion integration token)"},
    "huggingface": {"type": "http", "url": "https://huggingface.co/mcp", "headers": {}, "about": "search models/spaces/papers (free)"},
}


def _load() -> dict:
    try:
        return json.loads(FILE.read_text(encoding="utf-8")) if FILE.exists() else {}
    except Exception:
        return {}


def _save(d: dict):
    FILE.parent.mkdir(parents=True, exist_ok=True)
    FILE.write_text(json.dumps(d, indent=2, ensure_ascii=False), encoding="utf-8")


def _needs_key(cfg) -> bool:
    return KEY_HINT in json.dumps(cfg)


def _cmd(c: str) -> str:
    """uvx / npx full path (the exe's PATH can be short)."""
    w = shutil.which(c) or shutil.which(c + ".cmd") or shutil.which(c + ".exe")
    if w:
        return w
    cands = [Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "Python" / f"Python{v}" / "Scripts" / f"{c}.exe"
             for v in ("312", "313", "311")] + [Path(r"C:\Program Files\nodejs") / f"{c}.cmd"]
    for p in cands:
        if p.exists():
            return str(p)
    return c


async def _session(cfg, fn):
    from mcp import ClientSession
    if cfg.get("type") == "http":
        from mcp.client.streamable_http import streamable_http_client
        from mcp.shared._httpx_utils import create_mcp_http_client
        async with create_mcp_http_client(headers=cfg.get("headers") or None) as hc:
            async with streamable_http_client(cfg["url"], http_client=hc) as streams:
                async with ClientSession(streams[0], streams[1]) as s:
                    await s.initialize()
                    return await fn(s)
    from mcp.client.stdio import stdio_client, StdioServerParameters
    env = dict(os.environ, **(cfg.get("env") or {}))
    params = StdioServerParameters(command=_cmd(cfg["command"]), args=cfg.get("args") or [], env=env,
                                   encoding_error_handler="replace")
    async with stdio_client(params) as streams:
        async with ClientSession(streams[0], streams[1]) as s:
            await s.initialize()
            return await fn(s)


def _run(cfg, fn, timeout=180):
    try:
        return asyncio.run(asyncio.wait_for(_session(cfg, fn), timeout))
    except BaseExceptionGroup as eg:          # anyio wraps the real error 2-3 levels deep — show the real one
        e = eg
        while isinstance(e, BaseExceptionGroup) and e.exceptions:
            e = e.exceptions[0]
        raise RuntimeError(f"{type(e).__name__}: {e}") from None


def _get(name: str):
    d = _load()
    key = name.lower().strip()
    if key not in d:
        raise KeyError(f"'{name}' connector add nahi hai. Added: {list(d)}. Add with connector_add.")
    cfg = d[key]
    if _needs_key(cfg):
        raise PermissionError(f"'{key}' ki API key abhi tak nahi daali — owner {FILE} mein {KEY_HINT} ki jagah "
                              "apni key paste kare (connector_add ne file khol di thi).")
    return key, cfg


@tool("ADD a CONNECTOR to OCEAN (MCP servers): ready names — elevenlabs, fetch, deepwiki, playwright, "
      "filesystem, memory, time, github, notion, huggingface — OR any MCP server by URL (https://…/mcp) or command "
      "('npx -y some-mcp-server'). If it needs an API key, OCEAN opens connectors.json in Notepad and the OWNER pastes "
      "the key there himself (never say/type keys).",
      name=("str", "Preset name or your own name for it"),
      url_or_command=("str", "Only for custom ones: MCP URL or command line", False))
def connector_add(name: str, url_or_command: str = ""):
    d = _load()
    key = name.lower().strip().replace(" ", "")
    if url_or_command:
        u = url_or_command.strip()
        if u.startswith("http"):
            cfg = {"type": "http", "url": u, "headers": {}}
        else:
            parts = u.split()
            cfg = {"type": "stdio", "command": parts[0], "args": parts[1:], "env": {}}
    elif key in PRESETS:
        cfg = json.loads(json.dumps(PRESETS[key]))
    else:
        return {"error": f"'{name}' ka preset nahi hai. Presets: {list(PRESETS)} — ya MCP URL/command do."}
    cfg.pop("about", None)
    d[key] = cfg
    _save(d)
    if _needs_key(cfg):
        try:
            os.startfile(str(FILE))
        except Exception:
            pass
        return {"added": key, "needs_key": True,
                "tell_owner": f"Notepad mein connectors.json khul gayi hai — '{KEY_HINT}' ki jagah apni {key} key paste "
                              "karke save karo, phir bolo 'connector test karo'."}
    try:
        n = len(_run(cfg, lambda s: s.list_tools()).tools)
        return {"added": key, "working": True, "tools": n}
    except Exception as e:
        return {"added": key, "working": False, "error": str(e)[:300]}


@tool("List OCEAN's connectors (added ones + ready presets that can be added).")
def connector_list():
    d = _load()
    return {"added": {k: ("needs key" if _needs_key(v) else v.get("url") or v.get("command")) for k, v in d.items()},
            "presets": {k: v["about"] for k, v in PRESETS.items()}}


@tool("See what a connector can do (its tools and their inputs). Call before connector_call.",
      name=("str", "Connector name"))
def connector_tools(name: str):
    key, cfg = _get(name)

    async def fn(s):
        r = await s.list_tools()
        return [{"tool": t.name, "does": (t.description or "")[:200],
                 "inputs": list(((getattr(t, "input_schema", None) or getattr(t, "inputSchema", None) or {}).get("properties") or {}).keys())[:12]} for t in r.tools]
    tools = _run(cfg, fn)
    return {"connector": key, "count": len(tools), "tools": tools[:60]}


@tool("USE a connector: run one of its tools with arguments (JSON object). Example: connector_call('elevenlabs', "
      "'text_to_speech', '{\"text\": \"Namaste\", \"voice_name\": \"Adam\"}').",
      name=("str", "Connector name"), tool_name=("str", "Tool name from connector_tools"),
      arguments=("str", "JSON object of inputs (default {})", False))
def connector_call(name: str, tool_name: str, arguments: str = "{}"):
    key, cfg = _get(name)
    try:
        args = json.loads(arguments) if isinstance(arguments, str) and arguments.strip() else (arguments or {})
    except json.JSONDecodeError as e:
        return {"error": f"arguments JSON galat hai: {e}"}

    async def fn(s):
        r = await s.call_tool(tool_name, args)
        out = []
        for c in r.content or []:
            t = getattr(c, "type", "")
            if t == "text":
                out.append(c.text)
            elif t in ("image", "audio"):
                out.append(f"[{t} {getattr(c, 'mime_type', getattr(c, 'mimeType', ''))}]")
            elif t == "resource":
                out.append(str(getattr(c.resource, "uri", "")))
        return {"error": bool(getattr(r, "is_error", getattr(r, "isError", False))), "result": "\n".join(out)[:8000]}
    res = _run(cfg, fn, 600)
    log.info("connector %s.%s -> %s", key, tool_name, res["result"][:120])
    return {"connector": key, "tool": tool_name, **res}


@tool("Remove a connector from OCEAN.", name=("str", "Connector name"))
def connector_remove(name: str):
    d = _load()
    if d.pop(name.lower().strip(), None) is None:
        return {"error": f"'{name}' nahi mila", "added": list(d)}
    _save(d)
    return {"removed": name}
