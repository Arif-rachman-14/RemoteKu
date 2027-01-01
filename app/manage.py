import getpass, json, os, subprocess, sys, time
from pathlib import Path
D = Path(__file__).resolve().parent.parent
APP, DATA = D / "app", D / "data"
DATA.mkdir(exist_ok=True)
PY = D / "venv" / ("Scripts/pythonw.exe" if os.name == "nt" else "bin/python")
cf = DATA / "config.json"
cfg = {"port": 8765, "bind": "all", "terminal": os.name != "nt"}
if cf.exists(): cfg.update(json.loads(cf.read_text()))
save = lambda: cf.write_text(json.dumps(cfg))
sh = lambda *a: subprocess.run(a).returncode

def active():
    p = DATA / "port.txt"
    return p.read_text() if p.exists() else "-"

LINUX = sys.platform.startswith("linux")
UNIT = Path.home() / ".config/systemd/user/remoteku.service"
FW = DATA / "fw.txt"
if LINUX: os.environ.setdefault("XDG_RUNTIME_DIR", f"/run/user/{os.getuid()}")
root = lambda *a: sh(*a) if os.geteuid() == 0 else sh("sudo", *a)
active_unit = lambda name: sh("systemctl", "is-active", "--quiet", name) == 0

ya = lambda q: input(q + " (y/n) [n]: ").strip().lower() == "y"

def tailscale_static():
    """Cadangan tanpa dnf/apt: binary statis resmi (mis. RHEL yang belum terdaftar)."""
    import hashlib, platform, shutil, tarfile, tempfile, urllib.request
    arch = {"x86_64": "amd64", "aarch64": "arm64"}.get(platform.machine())
    if not arch or not shutil.which("systemctl"):
        return print("Pemasangan binary statis tidak didukung di sistem ini.")
    base = "https://pkgs.tailscale.com/stable/"
    get = lambda u: urllib.request.urlopen(u, timeout=60).read()
    try:
        name = json.loads(get(base + "?mode=json"))["Tarballs"][arch]
        print("Mengunduh", name)
        blob = get(base + name)
        if hashlib.sha256(blob).hexdigest() != get(base + name + ".sha256").decode().split()[0]:
            return print("Checksum tidak cocok, pemasangan dibatalkan.")
        with tempfile.TemporaryDirectory() as tmp:
            tgz = Path(tmp) / name
            tgz.write_bytes(blob)
            with tarfile.open(tgz) as t:
                # aman: arsip resmi yang checksum-nya sudah diperiksa
                t.extractall(tmp, **({"filter": "data"} if hasattr(tarfile, "data_filter") else {}))
            src = Path(tmp) / name[:-len(".tgz")]
            for mode, f, dst in (("755", "tailscale", "/usr/bin/tailscale"),
                                 ("755", "tailscaled", "/usr/sbin/tailscaled"),
                                 ("644", "systemd/tailscaled.service", "/etc/systemd/system/tailscaled.service"),
                                 ("644", "systemd/tailscaled.defaults", "/etc/default/tailscaled")):
                if root("install", "-D", "-m", mode, str(src / f), dst):
                    return print("Gagal menyalin", f)
    except (OSError, ValueError, KeyError, IndexError) as e:
        return print("Gagal memasang binary statis:", e)
    if shutil.which("restorecon"):  # label SELinux
        root("restorecon", "/usr/bin/tailscale", "/usr/sbin/tailscaled",
             "/etc/systemd/system/tailscaled.service", "/etc/default/tailscaled")
    root("systemctl", "daemon-reload")
    if root("systemctl", "enable", "--now", "tailscaled"):
        return print("Layanan tailscaled gagal jalan. Cek: sudo journalctl -u tailscaled")
    return "/usr/bin/tailscale"

def is_rhel():
    try: return 'ID="rhel"' in Path("/etc/os-release").read_text().splitlines()
    except OSError: return False

def tailscale_official():
    import shutil, urllib.request
    script = DATA / "tailscale-install.sh"
    try: urllib.request.urlretrieve("https://tailscale.com/install.sh", script)
    except OSError as e: return print("Gagal mengunduh:", e)
    root("sh", str(script)); script.unlink()
    return shutil.which("tailscale")

def tailscale_linux():
    """RHEL: pengguna memilih pakai subscription atau tidak. Distro lain: installer resmi."""
    if is_rhel():
        print("""RHEL terdeteksi. Pilih cara pasang Tailscale:
  1) Dengan subscription (daftar akun Red Hat, lalu pasang lewat dnf)
  2) Tanpa subscription (binary statis resmi Tailscale)
  0) Batal""")
        c = input("Pilih [2]: ").strip() or "2"
        if c == "2": return tailscale_static()
        if c != "1": return
        # gagal di sini bisa berarti sudah terdaftar, jadi tetap lanjut ke installer
        root("subscription-manager", "register")
    exe = tailscale_official()
    if not exe and ya("Installer resmi gagal. Coba binary statis?"):
        exe = tailscale_static()
    return exe

def clipboard():
    """Pasang xclip. Kalau tidak bisa, RemoteKu memakai clipboard bawaan (app/x11clip.py)."""
    import shutil
    if not LINUX or shutil.which("xclip"): return print("Clipboard siap.")
    builtin = "Memakai clipboard bawaan RemoteKu (teks, maksimal 200 KB)."
    if is_rhel():
        registered = not root("subscription-manager", "identity")
        if not registered:
            print("""Kamu belum subscribe Red Hat. Pilih:
  1) Login dan subscribe, lalu pasang xclip
  2) Tanpa subscription (clipboard bawaan)""")
            if input("Pilih [2]: ").strip() != "1": return print(builtin)
            if root("subscription-manager", "register"):
                return print("Pendaftaran gagal.", builtin)
        arch = os.uname().machine
        ver = next((l.split("=")[1].strip('"').split(".")[0] for l in Path("/etc/os-release").read_text().splitlines()
                    if l.startswith("VERSION_ID=")), "10")
        root("subscription-manager", "repos", "--enable", f"codeready-builder-for-rhel-{ver}-{arch}-rpms")
        root("dnf", "install", "-y", f"https://dl.fedoraproject.org/pub/epel/epel-release-latest-{ver}.noarch.rpm")
        root("dnf", "install", "-y", "xclip")
    elif ya("xclip belum ada. Pasang sekarang?"):
        for pm, args in (("apt-get", ["install", "-y"]), ("dnf", ["install", "-y"]),
                         ("pacman", ["-S", "--noconfirm"]), ("zypper", ["install", "-y"])):
            if shutil.which(pm):
                root(pm, *args, "xclip"); break
    print("xclip terpasang." if shutil.which("xclip") else builtin)

def check_system():
    """Tampilkan fitur yang bisa dipakai di komputer ini."""
    import platform, shutil
    from wayland import is_wayland
    gui = os.name == "nt" or sys.platform == "darwin" or bool(os.environ.get("DISPLAY")) or is_wayland()
    if not gui: screen = "tidak tersedia (tanpa desktop / dijalankan dari SSH)"
    elif is_wayland():
        gnome = "GNOME" in os.environ.get("XDG_CURRENT_DESKTOP", "").upper()
        screen = "GNOME Wayland" if gnome else "belum didukung (Wayland non-GNOME), pakai sesi X11"
    elif sys.platform == "darwin": screen = "perlu izin Screen Recording dan Accessibility"
    else: screen = "Windows" if os.name == "nt" else "X11"
    print(f"\n  Sistem      {platform.platform()}")
    print(f"  Dashboard   ya\n  Desktop     {screen}")
    print("  Terminal    " + ("ya" if os.name == "posix" else "belum didukung di Windows"))
    print("  Tailscale   " + ("terpasang" if shutil.which("tailscale") else "belum ditemukan di PATH"))

def tailscale():
    """Pasang Tailscale jika belum ada, selalu minta izin dulu."""
    import shutil
    exe = shutil.which("tailscale")
    win = Path(r"C:\Program Files\Tailscale\tailscale.exe")
    if not exe and win.exists(): exe = str(win)
    if not exe:
        if not ya("Tailscale belum terpasang. Pasang sekarang?"): return
        if os.name == "nt":
            sh("winget", "install", "-e", "--id", "Tailscale.Tailscale")
            exe = str(win) if win.exists() else None
        elif sys.platform == "darwin":
            if shutil.which("brew"): sh("brew", "install", "--cask", "tailscale")
            print("Buka aplikasi Tailscale lalu login. Kalau belum terpasang: tailscale.com/download")
            return
        else:
            exe = tailscale_linux()
        if not exe: return print("Tailscale belum terpasang. Coba manual: tailscale.com/download")
    if subprocess.run([exe, "ip", "-4"], capture_output=True).returncode and ya("Tailscale belum login. Login sekarang?"):
        helptext = subprocess.run([exe, "up", "--help"], capture_output=True, text=True, errors="ignore")
        cmd = [exe, "up"] + (["--qr"] if "-qr" in helptext.stdout + helptext.stderr else [])
        print("Scan QR code dengan HP, atau buka link yang muncul di browser.")
        root(*cmd) if LINUX else sh(*cmd)

def ports():
    p = cfg["port"]
    return ["8765-8799"] + ([] if 8765 <= p <= 8799 else [str(p)])

def firewall(ask_again=False):
    """Deteksi firewalld/ufw lalu buka port (sekali saja, dicatat di fw.txt)."""
    if not LINUX: return
    kind = "firewalld" if active_unit("firewalld") else "ufw" if active_unit("ufw") else None
    done = FW.read_text().split() if FW.exists() else []
    new = [p for p in ports() if p not in done]
    if not kind or not new or (cfg.get("fw_no") and not ask_again): return
    print(f"Firewall {kind} aktif. Port {', '.join(new)}/tcp perlu dibuka agar bisa diakses perangkat lain.")
    cfg["fw_no"] = not ya("Buka port sekarang?"); save()
    if cfg["fw_no"]: return
    print(f"Firewall {kind} aktif, membuka port {', '.join(new)} (mungkin diminta password sudo)")
    for p in new:
        if kind == "firewalld": ok = root("firewall-cmd", "--permanent", f"--add-port={p}/tcp") == 0
        else: ok = root("ufw", "allow", f"{p.replace('-', ':')}/tcp") == 0
        if ok: done.append(p)
        else: print(f"Gagal membuka port {p}.")
    if kind == "firewalld": root("firewall-cmd", "--reload")
    FW.write_text(" ".join(done))
    print("Alamat IP komputer ini:"); sh("hostname", "-I")

def uninstall():
    if input("Cabut RemoteKu dari komputer ini? (y/n) [n]: ").lower() != "y": return False
    service(False)
    if LINUX and FW.exists():
        for p in FW.read_text().split():
            if active_unit("firewalld"): root("firewall-cmd", "--permanent", f"--remove-port={p}/tcp")
            else: root("ufw", "delete", "allow", f"{p.replace('-', ':')}/tcp")
        if active_unit("firewalld"): root("firewall-cmd", "--reload")
    for n in ("config.json", "kode.txt", "port.txt", "fw.txt", "log.txt"):
        (DATA / n).unlink(missing_ok=True)
    import shutil
    shutil.rmtree(D / "venv", ignore_errors=True)
    print(f"Sudah dicabut. Folder Transfer dibiarkan. Hapus folder {D} kalau tidak dipakai lagi.")
    return True

def password():
    while True:
        a = getpass.getpass("Password baru (min 10 karakter): ")
        if len(a) >= 10 and a == getpass.getpass("Ulangi: "):
            (DATA / "kode.txt").write_text(a)
            if os.name != "nt": os.chmod(DATA / "kode.txt", 0o600)
            return
        print("Terlalu pendek atau tidak sama.")

def ask_settings():
    cfg["port"] = int(input(f"Port [{cfg['port']}]: ") or cfg["port"])
    cfg["bind"] = "tailscale" if input("Hanya lewat Tailscale? (y/n) [n]: ").lower() == "y" else "all"
    if os.name != "nt":
        cfg["terminal"] = input("Aktifkan terminal web? (y/n) [y]: ").lower() != "n"
    save()

def service(on):
    if on: firewall(True)
    if os.name == "nt":
        if not on: return sh("schtasks", "/delete", "/tn", "RemoteKu", "/f")
        sh("schtasks", "/create", "/tn", "RemoteKu", "/sc", "onlogon", "/f", "/tr", f'"{PY}" "{APP/"server.py"}"')
        sh("schtasks", "/run", "/tn", "RemoteKu")
    elif sys.platform == "darwin":
        p = Path.home() / "Library/LaunchAgents/id.remoteku.plist"
        sh("launchctl", "unload", str(p))
        if not on: return p.unlink(missing_ok=True)
        import plistlib
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(plistlib.dumps({"Label": "id.remoteku", "ProgramArguments": [str(PY), str(APP / "server.py")],
                                      "RunAtLoad": True, "KeepAlive": True}))
        sh("launchctl", "load", str(p))
    else:
        u = Path.home() / ".config/systemd/user/remoteku.service"
        if not on:
            sh("systemctl", "--user", "disable", "--now", "remoteku"); return u.unlink(missing_ok=True)
        env = "".join(f'Environment="{k}={os.environ[k]}"\n' for k in ("DISPLAY", "XAUTHORITY", "WAYLAND_DISPLAY", "XDG_SESSION_TYPE", "XDG_RUNTIME_DIR") if k in os.environ)
        u.parent.mkdir(parents=True, exist_ok=True)
        u.write_text(f'[Service]\nExecStart="{PY}" "{APP/"server.py"}"\nRestart=always\nRestartSec=5\n{env}\n[Install]\nWantedBy=default.target\n')
        sh("systemctl", "--user", "daemon-reload")
        sh("systemctl", "--user", "enable", "remoteku"); sh("systemctl", "--user", "restart", "remoteku")
        if sh("loginctl", "enable-linger", getpass.getuser()):
            root("loginctl", "enable-linger", getpass.getuser())
    print("Selesai.")

TTY = sys.stdout.isatty() and "NO_COLOR" not in os.environ
if TTY and os.name == "nt": os.system("")  # aktifkan warna ANSI
def paint(code, text): return f"\033[{code}m{text}\033[0m" if TTY else text

def menu():
    import shutil
    line = paint("90", "  " + "-" * 52)
    if LINUX: on = UNIT.exists() and active_unit_user()
    else: on = None
    state = paint("32", "aktif") if on else paint("33", "mati") if on is False else paint("90", "lihat Task Manager / launchd")
    print(f"\n{line}\n  {paint('1;36', 'RemoteKu')}   {paint('90', 'kendali komputer dari browser')}\n{line}")
    for k, v in (("Layanan", state), ("Port", f"{cfg['port']} (terakhir: {active()})"),
                 ("Akses", "hanya Tailscale" if cfg["bind"] == "tailscale" else "semua jaringan"),
                 ("Terminal", "aktif" if cfg["terminal"] else "nonaktif"),
                 ("Tailscale", "terpasang" if shutil.which("tailscale") else "belum ditemukan")):
        print(f"  {paint('90', k.ljust(11))}{v}")
    for title, items in (("Server", (("3", "Pasang / mulai ulang di latar belakang"), ("4", "Stop dan hapus latar belakang"), ("5", "Jalankan di sini (Ctrl+C untuk stop)"))),
                         ("Pengaturan", (("1", "Ganti password"), ("2", "Port, akses, terminal web"))),
                         ("Jaringan", (("7", "Pasang / login Tailscale"), ("8", "Buka port firewall"), ("9", "Siapkan clipboard"), ("c", "Cek dukungan sistem ini"))),
                         ("Lainnya", (("6", "Cabut (uninstall)"), ("0", "Keluar")))):
        print("\n  " + paint("1", title))
        for k, label in items: print(f"    {paint('36', k)}  {label}")
    print(line)

def active_unit_user():
    return subprocess.run(["systemctl", "--user", "is-active", "--quiet", "remoteku"], capture_output=True).returncode == 0

def quick_start():
    """Sudah di-setup: langsung jalankan. True jika tidak perlu menu."""
    if LINUX and UNIT.exists():
        sh("systemctl", "--user", "restart", "remoteku")
        time.sleep(3)
        if not active_unit_user():
            print("Layanan gagal jalan. Cek: journalctl --user -u remoteku")
            return False
        print(f"RemoteKu jalan di latar belakang, port {active()}. IP komputer ini:")
        sh("hostname", "-I")
    elif sys.platform == "darwin" and (Path.home() / "Library/LaunchAgents/id.remoteku.plist").exists():
        print(f"RemoteKu sudah terpasang di latar belakang, port {active()}.")
    else:
        try: sh(str(PY), str(APP / "server.py"))
        except KeyboardInterrupt: pass
    print("Pengaturan: sh run.sh menu")
    return True

def main():
    if sys.argv[1:] == ["uninstall"]:
        uninstall(); return
    first = not cf.exists()
    if first:
        print("\n=== RemoteKu: pengaturan awal ==="); tailscale(); clipboard()
        if not (DATA / "kode.txt").exists(): password()
        ask_settings()
        if not UNIT.exists() and input("Jalankan di latar belakang? (y/n) [y]: ").lower() != "n": service(True)
    if not (DATA / "kode.txt").exists(): password()
    firewall()
    if os.name != "nt" and not first and sys.argv[1:] != ["menu"] and quick_start(): return
    if LINUX and UNIT.exists() and sh("systemctl", "--user", "is-active", "--quiet", "remoteku"):
        print("Server latar belakang mati, menyalakan lagi...")
        sh("systemctl", "--user", "restart", "remoteku")
    while True:
        menu()
        c = input(paint("36;1","  Pilih > ")).strip()
        if c == "1": password()
        elif c == "2": ask_settings(); print("Pilih 3 untuk menerapkan.")
        elif c == "3": service(True)
        elif c == "4": service(False)
        elif c == "5":
            try: sh(str(PY).replace("pythonw", "python"), str(APP / "server.py"))
            except KeyboardInterrupt: pass
        elif c == "6":
            if uninstall(): break
        elif c == "7": tailscale()
        elif c == "8": firewall(True)
        elif c == "9": clipboard()
        elif c == "c": check_system()
        elif c == "0": break

try: main()
except (KeyboardInterrupt, EOFError): print()
