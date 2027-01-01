"""Clipboard X11 tanpa xclip/xsel, memakai python-xlib."""
import select, threading, time
from Xlib import X, Xatom, display
from Xlib.protocol import event

LIMIT = 200_000  # byte; di atas ini perlu protokol INCR (pakai xclip)

def _open():
    d = display.Display()
    w = d.screen().root.create_window(0, 0, 1, 1, 0, X.CopyFromParent)
    return d, w, d.intern_atom("CLIPBOARD"), d.intern_atom("UTF8_STRING")

def get():
    d, w, clip, utf8 = _open()
    try:
        prop = d.intern_atom("REMOTEKU_CLIP")
        for target in (utf8, Xatom.STRING):
            w.convert_selection(clip, target, prop, X.CurrentTime); d.flush()
            end = time.time() + 3
            while time.time() < end:
                if not d.pending_events():
                    select.select([d], [], [], 0.1); continue
                e = d.next_event()
                if e.type != X.SelectionNotify: continue
                if e.property == X.NONE: break
                r = w.get_full_property(prop, X.AnyPropertyType)
                if r.property_type == d.intern_atom("INCR"):
                    raise RuntimeError("Teks terlalu besar, pasang xclip")
                return r.value.decode("utf-8" if target == utf8 else "latin-1", "replace")
        return ""
    finally:
        d.close()

def _serve(d, w, clip, utf8, data):
    targets = d.intern_atom("TARGETS")
    while True:  # tetap jadi pemilik clipboard sampai aplikasi lain menyalin
        e = d.next_event()
        if e.type == X.SelectionClear: break
        if e.type != X.SelectionRequest: continue
        prop = e.property or e.target
        if e.target == targets:
            e.requestor.change_property(prop, Xatom.ATOM, 32, [targets, utf8, Xatom.STRING])
        elif e.target in (utf8, Xatom.STRING):
            e.requestor.change_property(prop, e.target, 8, data)
        else:
            prop = X.NONE
        e.requestor.send_event(event.SelectionNotify(time=e.time, requestor=e.requestor,
            selection=e.selection, target=e.target, property=prop))
        d.flush()
    d.close()

def put(text):
    data = text.encode()
    if len(data) > LIMIT: raise RuntimeError("Teks terlalu besar, pasang xclip")
    d, w, clip, utf8 = _open()
    w.set_selection_owner(clip, X.CurrentTime); d.sync()
    threading.Thread(target=_serve, args=(d, w, clip, utf8, data), daemon=True).start()
