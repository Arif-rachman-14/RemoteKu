import asyncio, ctypes, hmac, io, ipaddress, json, secrets, socket, subprocess, sys, time, zlib
from pathlib import Path
if sys.stdout is None:  # mode latar belakang (pythonw)
    (Path(__file__).parent.parent / "data").mkdir(exist_ok=True)
    sys.stdout = sys.stderr = open(Path(__file__).parent.parent / "data/log.txt", "w", buffering=1, encoding="utf-8")
from concurrent.futures import ThreadPoolExecutor
import os, platform, random, shutil
import inputs, psutil, transfer
from inputs import key, type_text
from pathlib import Path
import mss
from PIL import Image
from aiohttp import web, WSMsgType

PORT = 8765
ROOT = Path(__file__).resolve().parent.parent
BASE, WEB = ROOT / "data", ROOT / "web"
BASE.mkdir(exist_ok=True)
cf = BASE / "config.json"
CFG = {"port": 8765, "bind": "all", "terminal": sys.platform != "win32"}
if cf.exists(): CFG.update(json.loads(cf.read_text()))
PORT = CFG["port"]

def load_code():
    f = BASE / "kode.txt"
    code = f.read_text(encoding="utf-8-sig").strip() if f.exists() else ""
    if len(code) < 8:
        code = secrets.token_urlsafe(12)  # acak, tersimpan di kode.txt
        f.write_text(code, encoding="utf-8")
    return code

CODE = load_code()
NETS = [ipaddress.ip_network(n) for n in
        ("127.0.0.0/8", "10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16", "100.64.0.0/10")]
fails = {}
sessions = {}  # token -> (kedaluwarsa, ip); hilang saat server restart
SESSION_TTL = 12 * 3600
pool = ThreadPoolExecutor(max_workers=1)
sct = None

def encode(img, quality, width):
    if img.width > width:
        img = img.resize((width, img.height * width // img.width), Image.BICUBIC if quality >= 75 else Image.BILINEAR, reducing_gap=2.0)
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=quality, subsampling=0 if quality >= 75 else 2)  # 4:4:4 = teks tajam
    return buf.getvalue()

def grab(mon, quality, width, last):
    if inputs.wl:
        w, h, raw = inputs.wl.frame()
        sig = (zlib.adler32(raw), mon, quality, width)
        m = {"left": 0, "top": 0, "width": w, "height": h}
        if sig == last:
            return None, sig, m, 1
        img = Image.frombytes("RGB", (w, h), raw, "raw", "BGRX")
        return encode(img, quality, width), sig, m, 1
    global sct
    sct = sct or mss.mss()
    mon = mon if 0 < mon < len(sct.monitors) else 1
    m = sct.monitors[mon]
    shot = sct.grab(m)
    sig = (zlib.adler32(shot.raw), mon, quality, width)
    if sig == last:
        return None, sig, m, len(sct.monitors) - 1
    img = Image.frombytes("RGB", shot.size, shot.bgra, "raw", "BGRX")
    return encode(img, quality, width), sig, m, len(sct.monitors) - 1

def handle(d, m, keys, btns):
    t = d.get("t")
    if t in ("move", "down", "up", "wheel") and m:
        x, y = (min(max(float(d[k]), 0), 1) for k in ("x", "y"))
        inputs.move(m["left"] + int(x * (m["width"] - 1)), m["top"] + int(y * (m["height"] - 1)))
    if t in ("down", "up") and d.get("b") in (0, 1, 2):
        inputs.button(d["b"], t == "down")
        (btns.add if t == "down" else btns.discard)(d["b"])
    elif t == "wheel":
        inputs.wheel(d["d"])
    elif t == "key":
        vk = int(d["k"]) & 255
        key(vk, d["down"])
        (keys.add if d["down"] else keys.discard)(vk)
    elif t == "text":
        type_text(str(d["s"])[:2000])

def release(keys, btns):
    for k in list(keys): key(k, False)
    for b in list(btns): inputs.button(b, False)
    keys.clear(); btns.clear()

# ---- web ----
@web.middleware
async def guard(req, handler):
    ip = ipaddress.ip_address(req.remote)
    if not any(ip in n for n in NETS):
        raise web.HTTPForbidden()
    return await handler(req)

async def home(req):
    return web.FileResponse(WEB / "dashboard.html", headers={"Cache-Control": "no-store"})

async def index(req):
    return web.FileResponse(WEB / "index.html", headers={"Cache-Control": "no-store"})

def machine_state():
    global sct
    if inputs.locked():
        return "locked"
    try:
        if inputs.wl:
            inputs.wl.frame()
        else:
            sct = sct or mss.mss()
            sct.grab({"left": 0, "top": 0, "width": 1, "height": 1})
    except Exception:
        return "nocapture"
    return "ready"

async def status(req):
    state = await asyncio.get_running_loop().run_in_executor(pool, machine_state)
    return web.json_response({"state": state}, headers={"Cache-Control": "no-store"})

async def auth(ws, req):
    n, until = fails.get(req.remote, (0, 0))
    if time.time() < until:
        await ws.close(code=4002); return False
    try:
        first = await ws.receive_json(timeout=15)
        sid = str(first.get("session", ""))
        if sid:  # pindah halaman tanpa password; sesi basi tidak dihitung salah password
            exp, ip = sessions.get(sid, (0, None))
            if exp < time.time() or ip != req.remote:
                await ws.close(code=4003); return False
            ok = True
        else:
            ok = hmac.compare_digest(str(first.get("code", "")).encode(), CODE.encode())
    except Exception:
        ok = False
    if not ok:
        n += 1
        fails[req.remote] = (0, time.time() + 900) if n >= 5 else (n, 0)
        print(f"[!] Password salah dari {req.remote}")
        await asyncio.sleep(2)
        await ws.close(code=4001); return False
    fails.pop(req.remote, None)
    print(f"[+] Terhubung: {req.remote}")
    if not sid:
        sid = secrets.token_urlsafe(24)
        sessions[sid] = (time.time() + SESSION_TTL, req.remote)
    req["session"] = sid
    await ws.send_json({"session": sid, "term": bool(CFG["terminal"] and os.name == "posix")})

    return True

def stats():
    m, d = psutil.virtual_memory(), psutil.disk_usage(os.path.abspath(os.sep))
    return {"host": socket.gethostname(), "os": platform.platform(), "cpu": psutil.cpu_percent(), "ram": m.percent,
            "disk": d.percent, "up": int(time.time() - psutil.boot_time()), "term": CFG["terminal"] and os.name == "posix"}

async def dash(req):
    if req.headers.get("Origin", "").split("//")[-1] != req.host:
        raise web.HTTPForbidden()
    ws = web.WebSocketResponse(heartbeat=20)
    await ws.prepare(req)
    if not await auth(ws, req):
        return ws
    loop, fd, proc = asyncio.get_running_loop(), None, None
    async def push():
        while not ws.closed:
            await ws.send_json(stats()); await asyncio.sleep(3)
    task = asyncio.create_task(push())
    if CFG["terminal"] and os.name == "posix":
        import pty
        fd, slave = pty.openpty()
        proc = subprocess.Popen([os.environ.get("SHELL") or shutil.which("bash") or "/bin/sh", "-i"], stdin=slave,
                                stdout=slave, stderr=slave, start_new_session=True, env={**os.environ, "TERM": "xterm-256color"})
        os.close(slave)
        def read():
            try: data = os.read(fd, 65536)
            except OSError: data = b""
            if data: loop.create_task(ws.send_bytes(data))
            else: loop.remove_reader(fd)
        loop.add_reader(fd, read)
    try:
        async for msg in ws:
            if msg.type == WSMsgType.TEXT:
                d = json.loads(msg.data)
                if d.get("logout"): sessions.pop(req["session"], None); await ws.close()
                elif fd is None: continue
                elif "in" in d: os.write(fd, d["in"].encode())
                elif "size" in d:
                    import fcntl, termios, struct
                    fcntl.ioctl(fd, termios.TIOCSWINSZ, struct.pack("HHHH", d["size"][0], d["size"][1], 0, 0))
    finally:
        task.cancel()
        if proc:
            loop.remove_reader(fd); os.close(fd); proc.kill(); proc.wait()
    return ws

async def ws_handler(req):
    origin = req.headers.get("Origin", "")
    if origin.split("//")[-1] != req.host:
        raise web.HTTPForbidden()
    ws = web.WebSocketResponse(heartbeat=20, max_msg_size=16384)
    await ws.prepare(req)
    if not await auth(ws, req):
        return ws
    token = secrets.token_urlsafe(24)
    transfer.tokens.add(token)
    await ws.send_json({"token": token})
    cfg = {"mon": 1, "q": 55, "w": 1600, "fps": 30}
    state = {"m": None}
    keys, btns = set(), set()
    credit = asyncio.Semaphore(2)  # 2 frame boleh di perjalanan

    async def sender():
        last, count = None, 0
        loop = asyncio.get_running_loop()
        t0 = loop.time()
        while not ws.closed:
            await credit.acquire()
            t0 = loop.time()
            try:
                jpg, last, m, total = await loop.run_in_executor(
                    pool, grab, cfg["mon"], cfg["q"], cfg["w"], last)
                state["m"] = m
                if total != count:
                    count = total
                    await ws.send_json({"monitors": total})
                if jpg:
                    await ws.send_bytes(jpg)
                else:
                    credit.release()
            except ConnectionError:
                break
            except Exception as e:
                print("[!] Gagal ambil layar:", e)
                await asyncio.sleep(2)
            await asyncio.sleep(max(0.001, 1 / cfg["fps"] - (loop.time() - t0)))

    task = asyncio.create_task(sender())
    try:
        async for msg in ws:
            if msg.type != WSMsgType.TEXT: continue
            try:
                d = json.loads(msg.data)
                if d["t"] == "ack": credit.release()
                elif d["t"] == "logout": sessions.pop(req["session"], None)
                elif d["t"] == "ping": await ws.send_json({"pong": d["id"]})
                elif d["t"] == "cfg":
                    cfg.update(mon=int(d["mon"]), q=min(max(int(d["q"]), 20), 90),
                               w=min(max(int(d["w"]), 640), 3840),
                               fps=min(max(int(d.get("fps", 30)), 5), 60))
                elif d["t"] == "release": release(keys, btns)
                else: handle(d, state["m"], keys, btns)
            except Exception as e:
                print("[!] Input:", e)
    finally:
        task.cancel()
        transfer.tokens.discard(token)
        release(keys, btns)
        print(f"[-] Putus: {req.remote}")
    return ws

def pick_port(hosts, want):
    """Pakai port pilihan; jika terpakai, ambil acak yang masih kosong (8766-8799)."""
    for p in [want, *random.sample(range(8766, 8800), 34)]:
        try:
            for h in ([hosts] if isinstance(hosts, str) else hosts):
                with socket.socket() as s:
                    if os.name == "posix":
                        s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
                    s.bind((h, p))
            return p
        except OSError:
            continue
    raise SystemExit("Semua port 8765-8799 terpakai.")

def addresses():
    out = []
    try:
        out += [a.address for addrs in psutil.net_if_addrs().values() for a in addrs
                if a.family == socket.AF_INET and not a.address.startswith(("127.", "169.254."))]
    except OSError: pass
    for exe in ("tailscale", r"C:\Program Files\Tailscale\tailscale.exe"):
        try:
            out += subprocess.check_output([exe, "ip", "-4"], text=True, timeout=5, creationflags=0x08000000).split()
            break
        except Exception: pass
    return sorted(set(out))

if __name__ == "__main__":
    inputs.awake()
    print("=" * 46, "\n  RemoteKu aktif")
    hosts = "0.0.0.0"
    if CFG["bind"] == "tailscale":
        hosts = [a for a in addresses() if a.startswith("100.")] + ["127.0.0.1"]
    PORT = pick_port(hosts, CFG["port"])
    (BASE / "port.txt").write_text(str(PORT))
    if PORT != CFG["port"]:
        print(f"  Port {CFG['port']} terpakai, memakai port {PORT}")
    for a in addresses(): print(f"  Buka: http://{a}:{PORT}")
    print("=" * 46)
    app = web.Application(middlewares=[guard])
    app.add_routes([web.get("/", home), web.get("/desktop", index), web.get("/dash", dash), web.get("/ws", ws_handler), web.get("/status", status), web.static("/vendor", WEB / "vendor"), *transfer.routes])
    web.run_app(app, host=hosts, port=PORT, print=None, access_log=None)
