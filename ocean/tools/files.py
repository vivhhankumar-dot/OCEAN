"""File knowledge + file actions. A low-priority background indexer keeps a SQLite map of the laptop's files
so 'where is X' answers in milliseconds."""
import os
import shutil
import sqlite3
import string
import threading
import time
from pathlib import Path

from send2trash import send2trash

from ..config import CFG, INDEX_DB, HOME
from ..core import tool, bus, log

SKIP_DIRS = {"$recycle.bin", "system volume information", "windows", "program files", "program files (x86)",
             "programdata", "appdata", "node_modules", ".git", "__pycache__", ".venv", "venv", ".cache",
             "site-packages", "winsxs", "$windows.~bt", "$windows.~ws", "recovery", "msocache", ".ocean-venv"}
PROTECTED = [Path(os.environ.get("WINDIR", r"C:\Windows")), Path(r"C:\Program Files"), Path(r"C:\Program Files (x86)")]


def human(n: float) -> str:
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if n < 1024 or unit == "TB":
            return f"{n:.0f} {unit}" if unit == "B" else f"{n:.1f} {unit}"
        n /= 1024


def known_folders() -> dict:
    od = Path(os.environ.get("OneDrive", HOME / "OneDrive"))
    out = {}
    for name in ("Desktop", "Documents", "Pictures", "Videos", "Music", "Downloads"):
        for base in (od, HOME):
            p = base / name
            if p.exists():
                out[name.lower()] = p
                break
    out["home"] = HOME
    return out


def resolve(path: str) -> Path:
    """Accept full paths, '~', or friendly names like 'desktop/notes.txt' / 'downloads'."""
    p = (path or "").strip().strip('"')
    if not p:
        raise ValueError("empty path")
    p = os.path.expandvars(os.path.expanduser(p))
    first = p.replace("\\", "/").split("/")[0].lower()
    kf = known_folders()
    if not os.path.isabs(p) and first in kf:
        rest = p.replace("\\", "/").split("/")[1:]
        return kf[first].joinpath(*rest)
    if not os.path.isabs(p):
        cand = kf["desktop"] / p
        if cand.exists():
            return cand
        hit = _db_find(Path(p).name, limit=1)
        if hit:
            return Path(hit[0]["path"])
    return Path(p)


def _guard(p: Path):
    rp = p.resolve()
    for prot in PROTECTED:
        try:
            rp.relative_to(prot)
            raise PermissionError(f"{rp} is a protected system location")
        except ValueError:
            pass


# ------------------------------------------------------------------ index
class Indexer:
    def __init__(self):
        self.ready = False
        self.count = 0

    def _conn(self):
        c = sqlite3.connect(str(INDEX_DB), timeout=10)
        c.execute("PRAGMA journal_mode=WAL")
        c.execute("CREATE TABLE IF NOT EXISTS f(path TEXT PRIMARY KEY, name TEXT, ext TEXT, size INTEGER,"
                  " mtime REAL, is_dir INTEGER)")
        c.execute("CREATE INDEX IF NOT EXISTS f_name ON f(name)")
        c.execute("CREATE TABLE IF NOT EXISTS meta(k TEXT PRIMARY KEY, v TEXT)")
        return c

    def roots(self):
        r = [HOME]
        for d in CFG.get("index_drives") or []:
            r.append(Path(d))
        # other fixed drives (D:, E: ...) are part of 'my laptop'
        for letter in string.ascii_uppercase[3:]:
            dp = Path(f"{letter}:\\")
            if dp.exists() and dp not in r:
                r.append(dp)
        return r

    def start(self):
        threading.Thread(target=self._run, daemon=True, name="indexer").start()

    def _run(self):
        try:
            c = self._conn()
            row = c.execute("SELECT v FROM meta WHERE k='last'").fetchone()
            self.count = c.execute("SELECT COUNT(*) FROM f").fetchone()[0]
            self.ready = self.count > 0
            if row and time.time() - float(row[0]) < 6 * 3600 and self.ready:
                bus.emit("index", files=self.count, state="ready")
                return
            time.sleep(8)       # let the app finish starting first
            bus.emit("index", files=self.count, state="scanning")
            stamp = time.time()
            batch, n = [], 0
            for root in self.roots():
                for dirpath, dirnames, filenames in os.walk(root, onerror=lambda e: None):
                    dirnames[:] = [d for d in dirnames if d.lower() not in SKIP_DIRS and not d.startswith(".")]
                    for name in filenames + dirnames:
                        fp = os.path.join(dirpath, name)
                        try:
                            st = os.stat(fp, follow_symlinks=False)
                        except OSError:
                            continue
                        isdir = name in dirnames
                        batch.append((fp, name.lower(), Path(name).suffix.lower(), 0 if isdir else st.st_size,
                                      st.st_mtime, int(isdir)))
                    if len(batch) >= 3000:
                        c.executemany("INSERT OR REPLACE INTO f VALUES(?,?,?,?,?,?)", batch)
                        c.commit()
                        n += len(batch)
                        batch.clear()
                        time.sleep(0.05)          # stay gentle on a slow laptop
            if batch:
                c.executemany("INSERT OR REPLACE INTO f VALUES(?,?,?,?,?,?)", batch)
                n += len(batch)
            c.execute("INSERT OR REPLACE INTO meta VALUES('last', ?)", (str(stamp),))
            c.commit()
            # drop rows for files that vanished
            gone = [r[0] for r in c.execute("SELECT path FROM f") if not os.path.exists(r[0])]
            c.executemany("DELETE FROM f WHERE path=?", [(g,) for g in gone])
            c.commit()
            self.count = c.execute("SELECT COUNT(*) FROM f").fetchone()[0]
            self.ready = True
            bus.emit("index", files=self.count, state="ready")
        except Exception:
            log.exception("indexer failed")

    def upsert(self, p: Path):
        try:
            st = p.stat()
            c = self._conn()
            c.execute("INSERT OR REPLACE INTO f VALUES(?,?,?,?,?,?)",
                      (str(p), p.name.lower(), p.suffix.lower(), 0 if p.is_dir() else st.st_size, st.st_mtime,
                       int(p.is_dir())))
            c.commit()
        except Exception:
            pass

    def remove(self, p: Path):
        try:
            c = self._conn()
            c.execute("DELETE FROM f WHERE path=? OR path LIKE ?", (str(p), str(p) + os.sep + "%"))
            c.commit()
        except Exception:
            pass


INDEX = Indexer()

# Everyday words -> file extensions, so "meri photos", "woh video", "gaane" just work.
CATEGORIES = {
    "photo": "jpg jpeg png heic webp gif bmp", "video": "mp4 mkv avi mov webm wmv flv m4v",
    "audio": "mp3 wav m4a flac aac ogg wma opus", "document": "pdf doc docx txt rtf odt ppt pptx xls xlsx csv",
    "pdf": "pdf", "word": "doc docx", "excel": "xls xlsx csv", "ppt": "ppt pptx", "zip": "zip rar 7z",
    "code": "py js ts html css java c cpp json", "app": "exe msi apk",
}
for _alias, _cat in {"photos": "photo", "image": "photo", "images": "photo", "pic": "photo", "pics": "photo",
                     "picture": "photo", "pictures": "photo", "tasveer": "photo", "videos": "video",
                     "movie": "video", "movies": "video", "film": "video", "song": "audio", "songs": "audio",
                     "music": "audio", "gaana": "audio", "gaane": "audio", "documents": "document",
                     "doc": "document", "docs": "document", "presentation": "ppt", "sheet": "excel",
                     "archive": "zip", "installer": "app", "media": "video audio"}.items():
    CATEGORIES[_alias] = " ".join(CATEGORIES[c] for c in _cat.split())


def ext_list(ext: str) -> list:
    """'mp4' / '.mp4,mkv' / 'video' / 'photos' -> ['.mp4', ...]."""
    out = []
    for w in (ext or "").lower().replace(",", " ").split():
        w = w.lstrip(".")
        out += CATEGORIES.get(w, w).split()
    return sorted({"." + e for e in out})


# ------------------------------------------------------------------ short-term context
# What was just played / found / opened, so "woh file", "usko delete karo", "pichhla wala" make sense.
CONTEXT = {}


def note_context(**kw):
    kw["at"] = time.strftime("%H:%M:%S")
    CONTEXT.update({k: v for k, v in kw.items() if v not in (None, "", [])})


def _db_find(query: str, ext: str = "", folder: str = "", limit: int = 20, kind: str = "any"):
    c = INDEX._conn()
    words = [w for w in query.lower().replace("*", " ").split() if w]
    sql, args = "SELECT path,size,mtime,is_dir FROM f WHERE 1=1", []
    for w in words:
        sql += " AND name LIKE ?"
        args.append(f"%{w}%")
    exts = ext_list(ext)
    if exts:
        sql += " AND ext IN (%s)" % ",".join("?" * len(exts))
        args.extend(exts)
    if folder:
        sql += " AND path LIKE ?"
        args.append(str(resolve(folder)) + "%")
    if kind == "file":
        sql += " AND is_dir=0"
    elif kind == "folder":
        sql += " AND is_dir=1"
    sql += " ORDER BY mtime DESC LIMIT ?"
    args.append(limit)
    return [{"path": r[0], "size": human(r[1]) if not r[3] else "folder",
             "modified": time.strftime("%d %b %Y %H:%M", time.localtime(r[2]))} for r in c.execute(sql, args)]


# ------------------------------------------------------------------ tools
@tool("Search the whole laptop for files or folders by name words (instant, uses OCEAN's index).",
      query=("str", "Words from the file name, e.g. 'invoice march' or 'krishna'"),
      ext=("str", "Optional type filter: an extension (mp4, pdf, 'jpg,png') or a category word: photo, video, "
                  "audio/song, document, pdf, word, excel, ppt, zip, code, app, media", False),
      folder=("str", "Optional folder to search inside (e.g. 'desktop', 'D:\\\\Movies')", False),
      kind=("str", "any/file/folder", False, ["any", "file", "folder"]))
def find_files(query: str, ext: str = "", folder: str = "", kind: str = "any"):
    hits = _db_find(query, ext, folder, 25, kind)
    if not hits and query.strip() and len(query.split()) > 1:
        # forgiving: spoken queries often carry extra words ("wala", "file", "meri") — retry with the longest word
        hits = _db_find(max(query.split(), key=len), ext, folder, 25, kind)
    if not hits and not INDEX.ready:
        return {"results": [], "note": "Index is still being built; try again in a minute."}
    note_context(last_search=query, last_results=[h["path"] for h in hits[:5]])
    if len(hits) == 1:
        note_context(last_file=hits[0]["path"])
    return {"results": hits, "count": len(hits),
            "tip": "Newest first. If several match, name the top 2-3 and ask which one (or act on #1 if clear)."}


@tool("What the user was just doing with OCEAN: the song/video playing now, the last file found/opened/moved, "
      "the last folder listed and the last search results. Use it to resolve 'woh file', 'usko', 'ye wala', "
      "'pichhla gaana', 'wahi folder', 'second wali' when the conversation itself doesn't make it clear.")
def recent_context():
    return dict(CONTEXT) or {"note": "nothing recent yet"}


@tool("Detailed info about a file or folder: size in MB/GB, type, created/modified dates, item count for folders.",
      path=("str", "Full path or friendly path like 'desktop/video.mp4'"))
def file_info(path: str):
    p = resolve(path)
    if not p.exists():
        return {"error": f"not found: {p}"}
    st = p.stat()
    info = {"path": str(p), "name": p.name, "type": "folder" if p.is_dir() else (p.suffix.lstrip(".").upper() or "file"),
            "created": time.strftime("%d %b %Y %I:%M %p", time.localtime(st.st_ctime)),
            "modified": time.strftime("%d %b %Y %I:%M %p", time.localtime(st.st_mtime))}
    if p.is_dir():
        total, files, dirs, t0 = 0, 0, 0, time.time()
        for dp, dn, fn in os.walk(p):
            dirs += len(dn)
            for f in fn:
                try:
                    total += os.path.getsize(os.path.join(dp, f))
                    files += 1
                except OSError:
                    pass
            if time.time() - t0 > 8:
                info["note"] = "partial (folder is huge)"
                break
        info.update(size=human(total), size_mb=round(total / 2**20, 1), files=files, subfolders=dirs)
    else:
        info.update(size=human(st.st_size), size_mb=round(st.st_size / 2**20, 2))
    return info


@tool("List what is inside a folder (names, sizes), newest first.",
      path=("str", "Folder path or friendly name (desktop, downloads, documents...)"),
      limit=("int", "Max items (default 40)", False))
def list_folder(path: str, limit: int = 40):
    p = resolve(path)
    if not p.is_dir():
        return {"error": f"not a folder: {p}"}
    items = []
    for e in os.scandir(p):
        try:
            st = e.stat()
            items.append((st.st_mtime, {"name": e.name, "folder": e.is_dir(),
                                        "size": "" if e.is_dir() else human(st.st_size)}))
        except OSError:
            pass
    items.sort(key=lambda x: -x[0])
    note_context(last_folder=str(p))
    return {"folder": str(p), "total_items": len(items), "items": [i[1] for i in items[:limit]]}


@tool("Open a file or folder with its default app (or reveal it in Explorer).",
      path=("str", "File/folder path or friendly name"),
      reveal=("bool", "true = open Explorer with the file selected", False))
def open_path(path: str, reveal: bool = False):
    import subprocess
    p = resolve(path)
    if not p.exists():
        return {"error": f"not found: {p}"}
    from .apps import track_launch
    track_launch()
    if reveal:
        subprocess.Popen(["explorer", "/select,", str(p)])
    else:
        os.startfile(str(p))
    note_context(**({"last_folder": str(p)} if p.is_dir() else {"last_file": str(p)}))
    return {"opened": str(p)}


def _dest(src: Path, destination: str) -> Path:
    d = resolve(destination)
    if d.is_dir() or destination.endswith(("\\", "/")) or (not d.suffix and not d.exists()):
        d.mkdir(parents=True, exist_ok=True)
        d = d / src.name
    return d


@tool("Move files/folders to another place.",
      sources=("list", "One or more source paths"),
      destination=("str", "Destination folder (or full new path)"))
def move_files(sources: list, destination: str):
    done = []
    for s in sources:
        src = resolve(s)
        _guard(src)
        if not src.exists():
            done.append({"source": s, "error": "not found"})
            continue
        dst = _dest(src, destination)
        _guard(dst)
        shutil.move(str(src), str(dst))
        INDEX.remove(src)
        INDEX.upsert(dst)
        done.append({"moved": str(src), "to": str(dst)})
        note_context(last_file=str(dst), last_folder=str(dst.parent))
    return {"results": done}


@tool("Copy files/folders to another place.",
      sources=("list", "One or more source paths"),
      destination=("str", "Destination folder (or full new path)"))
def copy_files(sources: list, destination: str):
    done = []
    for s in sources:
        src = resolve(s)
        if not src.exists():
            done.append({"source": s, "error": "not found"})
            continue
        dst = _dest(src, destination)
        _guard(dst)
        if src.is_dir():
            shutil.copytree(src, dst, dirs_exist_ok=True)
        else:
            shutil.copy2(src, dst)
        INDEX.upsert(dst)
        done.append({"copied": str(src), "to": str(dst), "size": file_info(str(dst)).get("size")})
        note_context(last_file=str(dst), last_folder=str(dst.parent))
    return {"results": done}


@tool("Delete files/folders by sending them to the Recycle Bin (recoverable). Before calling, tell the user "
      "exactly what will be deleted and get a yes; then pass confirmed=true.",
      paths=("list", "Paths to delete"),
      confirmed=("bool", "true only after the user said yes"))
def delete_files(paths: list, confirmed: bool):
    targets = []
    for s in paths:
        p = resolve(s)
        _guard(p)
        targets.append(p)
    if not confirmed:
        return {"needs_confirmation": [str(t) for t in targets]}
    done = []
    for p in targets:
        if not p.exists():
            done.append({"path": str(p), "error": "not found"})
            continue
        size = file_info(str(p)).get("size")
        send2trash(str(p))
        INDEX.remove(p)
        done.append({"recycled": str(p), "size": size})
    return {"results": done}


@tool("Rename a file or folder.", path=("str", "Current path"), new_name=("str", "New name (name only)"))
def rename(path: str, new_name: str):
    p = resolve(path)
    _guard(p)
    dst = p.with_name(new_name)
    p.rename(dst)
    INDEX.remove(p)
    INDEX.upsert(dst)
    note_context(last_file=str(dst))
    return {"renamed": str(dst)}


@tool("Create a new folder.", path=("str", "Folder path, e.g. 'desktop/Projects/New'"))
def create_folder(path: str):
    p = resolve(path)
    p.mkdir(parents=True, exist_ok=True)
    INDEX.upsert(p)
    return {"created": str(p)}


@tool("Read a text/code file's contents (first ~6000 chars).", path=("str", "File path"))
def read_text_file(path: str):
    p = resolve(path)
    return {"path": str(p), "text": p.read_text(encoding="utf-8", errors="replace")[:6000]}


@tool("Write (or append to) a text file.",
      path=("str", "File path"), text=("str", "Content"),
      append=("bool", "Append instead of overwrite", False))
def write_text_file(path: str, text: str, append: bool = False):
    p = resolve(path)
    _guard(p)
    p.parent.mkdir(parents=True, exist_ok=True)
    with open(p, "a" if append else "w", encoding="utf-8") as f:
        f.write(text)
    INDEX.upsert(p)
    return {"written": str(p), "size": human(p.stat().st_size)}


@tool("Biggest files on the laptop (or in a folder) — useful to free up space.",
      folder=("str", "Optional folder", False), limit=("int", "How many (default 15)", False))
def largest_files(folder: str = "", limit: int = 15):
    c = INDEX._conn()
    sql, args = "SELECT path,size FROM f WHERE is_dir=0", []
    if folder:
        sql += " AND path LIKE ?"
        args.append(str(resolve(folder)) + "%")
    sql += " ORDER BY size DESC LIMIT ?"
    args.append(limit)
    return {"files": [{"path": r[0], "size": human(r[1])} for r in c.execute(sql, args)]}


@tool("Files changed most recently on the laptop.",
      limit=("int", "How many (default 15)", False),
      ext=("str", "Optional extension or category word (photo, video, audio, document, pdf...)", False))
def recent_files(limit: int = 15, ext: str = ""):
    c = INDEX._conn()
    sql, args = "SELECT path,size,mtime FROM f WHERE is_dir=0", []
    exts = ext_list(ext)
    if exts:
        sql += " AND ext IN (%s)" % ",".join("?" * len(exts))
        args.extend(exts)
    sql += " ORDER BY mtime DESC LIMIT ?"
    args.append(limit)
    return {"files": [{"path": r[0], "size": human(r[1]),
                       "modified": time.strftime("%d %b %H:%M", time.localtime(r[2]))} for r in c.execute(sql, args)]}


@tool("Overview of the laptop's storage: drives and how many files OCEAN knows by type.")
def storage_overview():
    import psutil
    c = INDEX._conn()
    kinds = {"videos": (".mp4", ".mkv", ".avi", ".mov"), "images": (".jpg", ".jpeg", ".png", ".webp"),
             "documents": (".pdf", ".docx", ".doc", ".txt", ".xlsx", ".pptx"), "audio": (".mp3", ".wav", ".m4a"),
             "3d": (".blend", ".fbx", ".obj", ".glb")}
    by = {}
    for k, exts in kinds.items():
        q = ",".join("?" * len(exts))
        n, s = c.execute(f"SELECT COUNT(*), COALESCE(SUM(size),0) FROM f WHERE ext IN ({q})", exts).fetchone()
        by[k] = {"count": n, "total": human(s)}
    drives = []
    for p in psutil.disk_partitions():
        try:
            u = psutil.disk_usage(p.mountpoint)
            drives.append({"drive": p.mountpoint, "free": human(u.free), "total": human(u.total)})
        except Exception:
            pass
    return {"drives": drives, "indexed_items": INDEX.count, "by_type": by,
            "known_folders": {k: str(v) for k, v in known_folders().items()}}
