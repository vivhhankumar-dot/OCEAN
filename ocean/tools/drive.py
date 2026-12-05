"""Google Drive control (free Drive API through the owner's connected Google account — see gapi.google_connect):
find / list files, upload, download, create folders, share links, move to trash."""
import mimetypes
from pathlib import Path

from ..core import tool
from . import gapi

API = "https://www.googleapis.com/drive/v3"
UP = "https://www.googleapis.com/upload/drive/v3/files"
FIELDS = "files(id,name,mimeType,size,modifiedTime,webViewLink,parents)"
EXPORT = {"application/vnd.google-apps.document": ("application/pdf", ".pdf"),
          "application/vnd.google-apps.spreadsheet": ("application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", ".xlsx"),
          "application/vnd.google-apps.presentation": ("application/pdf", ".pdf")}


def _q(s):
    return s.replace("\\", "\\\\").replace("'", "\\'")


def _short(f):
    kind = "folder" if f.get("mimeType") == "application/vnd.google-apps.folder" else f.get("mimeType", "").split("/")[-1]
    return {"id": f["id"], "name": f["name"], "type": kind, "size": f.get("size"), "modified": f.get("modifiedTime", "")[:16],
            "link": f.get("webViewLink")}


def _folder_id(name):
    if not name:
        return None
    r = gapi.call("GET", API + "/files", params={"q": f"name='{_q(name)}' and mimeType='application/vnd.google-apps.folder' "
                                                      "and trashed=false", "fields": "files(id,name)", "pageSize": 1})
    if r.get("files"):
        return r["files"][0]["id"]
    return gapi.call("POST", API + "/files", json={"name": name, "mimeType": "application/vnd.google-apps.folder"})["id"]


def _find_one(name_or_id):
    if len(name_or_id) > 20 and " " not in name_or_id:
        try:
            return gapi.call("GET", API + f"/files/{name_or_id}", params={"fields": "id,name,mimeType,size,webViewLink"})
        except Exception:
            pass
    r = gapi.call("GET", API + "/files", params={"q": f"name contains '{_q(name_or_id)}' and trashed=false",
                                                 "fields": "files(id,name,mimeType,size,webViewLink)",
                                                 "orderBy": "modifiedTime desc", "pageSize": 1})
    if not r.get("files"):
        raise RuntimeError(f"No Drive file matching '{name_or_id}'")
    return r["files"][0]


@tool("Google Drive: list recent files or search by name/words (optionally inside a folder).",
      query=("str", "Words in the file name or content (empty = most recent files)", False),
      folder=("str", "Only inside this folder name", False), limit=("int", "How many (default 10)", False))
def drive_files(query: str = "", folder: str = "", limit: int = 10):
    q = ["trashed=false"]
    if query:
        q.append(f"(name contains '{_q(query)}' or fullText contains '{_q(query)}')")
    if folder:
        fid = _find_one(folder)["id"]
        q.append(f"'{fid}' in parents")
    r = gapi.call("GET", API + "/files", params={"q": " and ".join(q), "fields": FIELDS, "pageSize": int(limit),
                                                 "orderBy": "modifiedTime desc"})
    return {"files": [_short(f) for f in r.get("files", [])]}


@tool("Upload a file from this laptop to Google Drive (optionally into a folder, created if missing). Returns the link.",
      path=("str", "Local file path"), folder=("str", "Drive folder name", False))
def drive_upload(path: str, folder: str = ""):
    p = Path(path).expanduser()
    if not p.exists():
        return {"error": f"File not found: {path}"}
    meta = {"name": p.name}
    fid = _folder_id(folder)
    if fid:
        meta["parents"] = [fid]
    ctype = mimetypes.guess_type(str(p))[0] or "application/octet-stream"
    import json
    boundary = "oceanboundary7f3"
    body = (f"--{boundary}\r\nContent-Type: application/json; charset=UTF-8\r\n\r\n{json.dumps(meta)}\r\n"
            f"--{boundary}\r\nContent-Type: {ctype}\r\n\r\n").encode() + p.read_bytes() + f"\r\n--{boundary}--".encode()
    r = gapi.call("POST", UP, params={"uploadType": "multipart", "fields": "id,name,webViewLink"}, data=body,
                  headers={"Content-Type": f"multipart/related; boundary={boundary}"}, timeout=600)
    return {"uploaded": r["name"], "id": r["id"], "link": r.get("webViewLink"), "folder": folder or "My Drive"}


@tool("Download a file from Google Drive to the laptop's Downloads folder (Google Docs/Sheets/Slides are exported).",
      name=("str", "File name (or words from it) or file id"))
def drive_download(name: str):
    f = _find_one(name)
    dl = Path.home() / "Downloads"
    mt = f.get("mimeType", "")
    if mt in EXPORT:
        exp, ext = EXPORT[mt]
        data = gapi.call("GET", API + f"/files/{f['id']}/export", params={"mimeType": exp}, raw=True, timeout=300)
        out = dl / (f["name"] + ext)
    elif mt.startswith("application/vnd.google-apps"):
        return {"error": f"'{f['name']}' is a Google {mt.split('.')[-1]} that can't be downloaded as a file"}
    else:
        data = gapi.call("GET", API + f"/files/{f['id']}", params={"alt": "media"}, raw=True, timeout=600)
        out = dl / f["name"]
    out.write_bytes(data)
    return {"downloaded": str(out), "size_kb": round(len(data) / 1024)}


@tool("Create a folder in Google Drive.", name=("str", "Folder name"))
def drive_new_folder(name: str):
    return {"folder": name, "id": _folder_id(name)}


@tool("Share a Drive file: get an 'anyone with the link can view' link, or share with a person's email. Read the "
      "file name + who it goes to back to the user and get a yes first, then confirmed=true.",
      name=("str", "File name or id"), email=("str", "Person's email (empty = anyone with the link)", False),
      role=("str", "reader / commenter / writer", False, ["reader", "commenter", "writer"]),
      confirmed=("bool", "true only after the user said yes"))
def drive_share(name: str, confirmed: bool, email: str = "", role: str = "reader"):
    f = _find_one(name)
    if not confirmed:
        return {"needs_confirmation": {"file": f["name"], "with": email or "anyone with the link", "role": role}}
    perm = {"type": "user", "role": role, "emailAddress": email} if email else {"type": "anyone", "role": role}
    gapi.call("POST", API + f"/files/{f['id']}/permissions", json=perm,
              params={"sendNotificationEmail": "true" if email else "false"})
    link = gapi.call("GET", API + f"/files/{f['id']}", params={"fields": "webViewLink"}).get("webViewLink")
    return {"shared": f["name"], "with": email or "anyone with the link", "link": link}


@tool("Move a Drive file to the Drive trash (recoverable for 30 days). Needs the user's yes → confirmed=true.",
      name=("str", "File name or id"), confirmed=("bool", "true only after the user said yes"))
def drive_trash(name: str, confirmed: bool):
    f = _find_one(name)
    if not confirmed:
        return {"needs_confirmation": f"Move '{f['name']}' to Drive trash?"}
    gapi.call("PATCH", API + f"/files/{f['id']}", json={"trashed": True})
    return {"trashed": f["name"]}
