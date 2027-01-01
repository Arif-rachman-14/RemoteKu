"""Clipboard dan transfer file. Semua akses butuh token dari sesi yang sudah login."""
import asyncio, os, re, secrets, shutil, subprocess, sys, time
from pathlib import Path
from urllib.parse import quote
import psutil
from aiohttp import web

DIR = Path(__file__).resolve().parent.parent / "Transfer"
tokens, shared, tickets = set(), {}, {}

def run(cmd, data=None, env=None):
    return subprocess.run(cmd, input=data, capture_output=True, timeout=15, env=env,
                          creationflags=0x08000000 if os.name == "nt" else 0).stdout.decode("utf-8", "replace")

def ps(script, data=None, **env):
    head = "[Console]::InputEncoding=[Console]::OutputEncoding=New-Object Text.UTF8Encoding $false;"
    return run(["powershell", "-STA", "-NoProfile", "-Command", head + script], data, {**os.environ, **env})

def get_clip():
    files, text = [], ""
    if os.name == "nt":
        files = ps("Get-Clipboard -Format FileDropList | % { $_.FullName }").splitlines()
        if not files: text = ps("[Console]::Out.Write((Get-Clipboard -Raw))")
    elif sys.platform == "darwin": text = run(["pbpaste"])
    elif shutil.which("xclip"): text = run(["xclip", "-selection", "clipboard", "-o"])
    else:
        import x11clip
        text = x11clip.get()
    return files, text

def set_clip(text=None, path=None):
    if os.name == "nt":
        if path: ps("Set-Clipboard -LiteralPath $env:RK_FILE", RK_FILE=path)
        else: ps("Set-Clipboard -Value ([Console]::In.ReadToEnd())", text.encode())
    elif text is not None:
        if sys.platform != "darwin" and not shutil.which("xclip"):
            import x11clip
            return x11clip.put(text)
        cmd = ["pbcopy"] if sys.platform == "darwin" else ["xclip", "-selection", "clipboard"]
        subprocess.run(cmd, input=text.encode(), timeout=15, check=True)

def check(req):
    if req.headers.get("X-Token", "") not in tokens:
        raise web.HTTPForbidden()

def share(p):
    i = secrets.token_urlsafe(8); shared[i] = Path(p)
    return {"id": i, "name": Path(p).name, "size": Path(p).stat().st_size}

async def clip_get(req):
    check(req)
    try: files, text = await asyncio.to_thread(get_clip)
    except Exception as e: return web.json_response({"error": str(e)}, status=500)
    listed = files or ([p for p in DIR.glob("*") if p.is_file()] if req.query.get("all") else [])
    return web.json_response({"text": text[:1_000_000], "files": [share(p) for p in listed if Path(p).is_file()]})

async def clip_set(req):
    check(req)
    d = await req.json()
    try:
        p = shared.get(d.get("id"))
        await asyncio.to_thread(set_clip, d.get("text"), str(p) if p else None)
    except Exception as e: return web.json_response({"error": str(e)}, status=500)
    return web.json_response({})

async def upload(req):
    check(req)
    name = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", req.query.get("name", "")).strip(" .") or "file"
    DIR.mkdir(exist_ok=True)
    p, n = DIR / name, 1
    while p.exists():
        p = DIR / f"{Path(name).stem} ({n}){Path(name).suffix}"; n += 1
    try:
        with open(p, "wb") as f:
            async for chunk in req.content.iter_chunked(1 << 20):
                f.write(chunk)
    except BaseException:
        p.unlink(missing_ok=True); raise
    return web.json_response(share(p))

async def download(req):
    check(req)
    p = shared.get(req.query.get("id"))
    if not p or not p.is_file(): raise web.HTTPNotFound()
    return web.FileResponse(p)

# ---- jelajah file PC ----
def roots():
    home = Path.home()
    out = [(n, home / d) for n, d in (("Home", ""), ("Desktop", "Desktop"), ("Unduhan", "Downloads"),
           ("Dokumen", "Documents"), ("Gambar", "Pictures"), ("Video", "Videos"), ("Musik", "Music"))]
    out.append(("Folder Transfer", DIR))
    if os.name == "nt":  # server bisa jalan sebagai SYSTEM, jadi sertakan folder semua user
        out.append(("Semua user", Path(os.environ.get("SystemDrive", "C:") + "\\Users")))
        out += [(f"Drive {d.device}", Path(d.mountpoint)) for d in psutil.disk_partitions()]
    else:
        out.append(("Root /", Path("/")))
        for base in ("/media", "/run/media", "/mnt", "/Volumes"):  # USB, HDD eksternal
            for pattern in ("*",) if base in ("/mnt", "/Volumes") else ("*", "*/*"):
                out += [(str(p), p) for p in Path(base).glob(pattern)]
    found = []
    for name, p in out:
        try:
            if p.is_dir(): found.append({"name": name, "path": str(p), "dir": True})
        except OSError: pass
    return {"path": "", "parent": None, "items": found}

def listdir(path):
    if not path: return roots()
    p = Path(path).resolve()
    items = []
    with os.scandir(p) as it:
        for e in it:
            try:
                d = e.is_dir()
                if not d and not e.is_file(): continue
                items.append({"name": e.name, "path": e.path, "dir": d, "size": 0 if d else e.stat().st_size})
            except OSError: pass
    items.sort(key=lambda i: (not i["dir"], i["name"].lower()))
    return {"path": str(p), "parent": "" if p.parent == p else str(p.parent), "items": items}

async def ls(req):
    check(req)
    try: return web.json_response(await asyncio.to_thread(listdir, req.query.get("path", "")))
    except PermissionError: return web.json_response({"error": "akses ditolak"}, status=403)
    except (OSError, ValueError) as e: return web.json_response({"error": str(e)}, status=400)

async def link(req):
    """Tiket unduh, agar browser bisa mengunduh langsung tanpa header token."""
    check(req)
    p = Path((await req.json()).get("path", ""))
    if not p.is_file(): raise web.HTTPNotFound()
    t = secrets.token_urlsafe(24)
    tickets[t] = (p, req.headers["X-Token"], req.remote, time.time() + 3600)
    print(f"[+] {req.remote} mengunduh {p}")
    return web.json_response({"url": f"/dl?t={t}"})

async def dl(req):
    p, token, ip, until = tickets.get(req.query.get("t"), (None, None, None, 0))
    # tiket mati jika sesi putus, beda IP, atau lewat 1 jam
    if token not in tokens or ip != req.remote or time.time() > until: raise web.HTTPForbidden()
    if not p.is_file(): raise web.HTTPNotFound()
    return web.FileResponse(p, headers={"Content-Disposition": f"attachment; filename*=UTF-8''{quote(p.name)}",
                                        "Cache-Control": "no-store"})

routes = [web.get("/clip", clip_get), web.post("/clip", clip_set), web.post("/upload", upload), web.get("/file", download),
          web.get("/ls", ls), web.post("/link", link), web.get("/dl", dl)]
