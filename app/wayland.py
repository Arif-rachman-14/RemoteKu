"""Layar dan input GNOME Wayland (mis. RHEL 10) lewat Mutter + PipeWire.

Diimpor server.py (kelas Wayland). Dijalankan /usr/bin/python3 sebagai proses pembantu,
karena python3-gobject milik sistem tidak terlihat dari venv.
"""
import json, os, struct, subprocess, sys, threading, time
from pathlib import Path

def is_wayland():
    return sys.platform.startswith("linux") and bool(
        os.environ.get("WAYLAND_DISPLAY") or os.environ.get("XDG_SESSION_TYPE") == "wayland"
        or (Path(os.environ.get("XDG_RUNTIME_DIR") or f"/run/user/{os.getuid()}") / "wayland-0").exists())

class Wayland:
    def __init__(self):
        self.proc, self.img, self.started = None, None, 0
        self.ready = threading.Event()

    def frame(self):
        """(lebar, tinggi, piksel BGRx) terbaru. Menyalakan pembantu bila belum jalan."""
        if not self.proc or self.proc.poll() is not None:
            if time.time() - self.started < 5:
                raise RuntimeError("Capture Wayland gagal, lihat pesan [wayland] di log")
            self.started, self.img = time.time(), None
            self.ready.clear()
            self.proc = subprocess.Popen(["/usr/bin/python3", __file__], stdin=subprocess.PIPE, stdout=subprocess.PIPE)
            threading.Thread(target=self._read, args=(self.proc,), daemon=True).start()
        if not self.ready.wait(5) or not self.img:
            raise RuntimeError("Belum ada gambar dari GNOME (layar terkunci, atau lihat log)")
        return self.img

    def _read(self, proc):
        while True:
            head = proc.stdout.read(12)
            if len(head) < 12: break
            w, h, n = struct.unpack(">III", head)
            self.img = (w, h, proc.stdout.read(n))
            self.ready.set()
        self.img = None
        self.ready.set()

    def send(self, *msg):
        try:
            self.proc.stdin.write((json.dumps(msg) + "\n").encode())
            self.proc.stdin.flush()
        except (AttributeError, OSError):
            pass  # pembantu belum jalan

def helper():
    import gi
    gi.require_version("Gst", "1.0")
    from gi.repository import Gio, GLib, Gst
    Gst.init(None)
    bus = Gio.bus_get_sync(Gio.BusType.SESSION)
    RD, SC = "org.gnome.Mutter.RemoteDesktop", "org.gnome.Mutter.ScreenCast"

    def call(name, path, iface, method, sig=None, *args):
        v = GLib.Variant(sig, args) if sig else None
        r = bus.call_sync(name, path, iface, method, v, None, Gio.DBusCallFlags.NONE, 5000, None)
        return r.unpack() if r else ()

    try:
        call(RD, "/org/gnome/Mutter/RemoteDesktop", "org.freedesktop.DBus.Peer", "Ping")
    except GLib.Error:
        sys.exit("[wayland] Desktop ini bukan GNOME. Wayland baru didukung di GNOME; login pakai sesi X11/Xorg.")
    rd = call(RD, "/org/gnome/Mutter/RemoteDesktop", RD, "CreateSession")[0]
    sid = call(RD, rd, "org.freedesktop.DBus.Properties", "Get", "(ss)", RD + ".Session", "SessionId")[0]
    sc = call(SC, "/org/gnome/Mutter/ScreenCast", SC, "CreateSession", "(a{sv})",
              {"remote-desktop-session-id": GLib.Variant("s", sid)})[0]
    stream = call(SC, sc, SC + ".Session", "RecordMonitor", "(sa{sv})", "",  # "" = monitor utama
                  {"cursor-mode": GLib.Variant("u", 1)})[0]
    loop, keep = GLib.MainLoop(), []

    def on_sample(sink):
        sample = sink.emit("pull-sample")
        buf, caps = sample.get_buffer(), sample.get_caps().get_structure(0)
        w, h = caps.get_value("width"), caps.get_value("height")
        data = buf.extract_dup(0, buf.get_size())
        try:
            sys.stdout.buffer.write(struct.pack(">III", w, h, len(data)) + data)
            sys.stdout.buffer.flush()
        except OSError:
            loop.quit()
        return Gst.FlowReturn.OK

    def on_stream(*a):
        node = a[5].unpack()[0]
        pipe = Gst.parse_launch(f"pipewiresrc path={node} do-timestamp=true keepalive-time=1000 ! videoconvert "
                                "! video/x-raw,format=BGRx ! appsink name=s emit-signals=true max-buffers=1 drop=true sync=false")
        pipe.get_by_name("s").connect("new-sample", on_sample)
        gbus = pipe.get_bus(); gbus.add_signal_watch()
        gbus.connect("message::error", lambda _, m: (print("[wayland]", m.parse_error()[0], file=sys.stderr), loop.quit()))
        pipe.set_state(Gst.State.PLAYING)
        keep.append(pipe)

    bus.signal_subscribe(SC, SC + ".Stream", "PipeWireStreamAdded", stream, None, Gio.DBusSignalFlags.NONE, on_stream)
    bus.signal_subscribe(RD, RD + ".Session", "Closed", rd, None, Gio.DBusSignalFlags.NONE, lambda *a: loop.quit())
    call(RD, rd, RD + ".Session", "Start")

    INPUT = {"key": ("NotifyKeyboardKeysym", "(ub)"), "button": ("NotifyPointerButton", "(ib)"),
             "wheel": ("NotifyPointerAxisDiscrete", "(ui)"), "move": ("NotifyPointerMotionAbsolute", "(sdd)")}

    def on_input(src, cond):
        line = sys.stdin.readline()
        if not line:
            loop.quit(); return False
        try:
            kind, *args = json.loads(line)
            if kind == "move": args = [stream, *args]
            method, sig = INPUT[kind]
            call(RD, rd, RD + ".Session", method, sig, *args)
        except Exception as e:
            print("[wayland] input:", e, file=sys.stderr)
        return True

    GLib.io_add_watch(sys.stdin, GLib.IO_IN | GLib.IO_HUP, on_input)
    loop.run()

if __name__ == "__main__":
    try: helper()
    except Exception as e: sys.exit(f"[wayland] {e}")
