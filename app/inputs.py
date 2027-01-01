"""Mouse/keyboard per OS: Windows (WinAPI), Linux X11 (XTest), macOS (pynput)."""
import ctypes, sys
NAMES = {8:"BackSpace",9:"Tab",13:"Return",16:"Shift_L",17:"Control_L",18:"Alt_L",20:"Caps_Lock",27:"Escape",32:"space",33:"Prior",34:"Next",35:"End",36:"Home",37:"Left",38:"Up",39:"Right",40:"Down",45:"Insert",46:"Delete",91:"Super_L",186:"semicolon",187:"equal",188:"comma",189:"minus",190:"period",191:"slash",192:"grave",219:"bracketleft",220:"backslash",221:"bracketright",222:"apostrophe"}
NAMES.update({v: chr(v).lower() for v in [*range(48,58), *range(65,91)]})
NAMES.update({111+i: f"F{i}" for i in range(1,13)})

if sys.platform == "win32":
    from ctypes import wintypes as w
    u = ctypes.windll.user32
    try: ctypes.windll.shcore.SetProcessDpiAwareness(2)
    except Exception: u.SetProcessDPIAware()
    u.OpenInputDesktop.restype = w.HANDLE; u.CloseDesktop.argtypes = [w.HANDLE]
    class KI(ctypes.Structure): _fields_=[("vk",w.WORD),("scan",w.WORD),("flags",w.DWORD),("time",w.DWORD),("extra",ctypes.c_size_t)]
    class MI(ctypes.Structure): _fields_=[("dx",w.LONG),("dy",w.LONG),("data",w.DWORD),("flags",w.DWORD),("time",w.DWORD),("extra",ctypes.c_size_t)]
    class U(ctypes.Union): _fields_=[("ki",KI),("mi",MI)]
    class INPUT(ctypes.Structure): _fields_=[("type",w.DWORD),("u",U)]
    def awake(): ctypes.windll.kernel32.SetThreadExecutionState(0x80000003)
    def locked():
        d = u.OpenInputDesktop(0, False, 0x0100)
        if d: u.CloseDesktop(d)
        return not d
    def move(x, y): u.SetCursorPos(x, y)
    def button(b, down): u.mouse_event({0:(2,4),1:(32,64),2:(8,16)}[b][0 if down else 1],0,0,0,0)
    def wheel(d): u.mouse_event(0x0800,0,0,-120 if d>0 else 120,0)
    def key(vk, down):
        ext = 1 if vk in range(33,47) or vk in (91,92,93,111,163,165) else 0
        u.keybd_event(vk, u.MapVirtualKeyW(vk,0), ext | (0 if down else 2), 0)
    def type_text(s):
        raw = s.encode("utf-16-le")
        for i in range(0,len(raw),2):
            for f in (4,6):
                p = INPUT(1,U(ki=KI(0,int.from_bytes(raw[i:i+2],"little"),f,0,0)))
                u.SendInput(1,ctypes.byref(p),ctypes.sizeof(INPUT))
else:
    def awake(): pass
    def locked(): return False
    if sys.platform == "darwin":
        from pynput import mouse, keyboard
        ms, kb = mouse.Controller(), keyboard.Controller()
        MAC = {"BackSpace":"backspace","Tab":"tab","Return":"enter","Shift_L":"shift","Control_L":"ctrl","Alt_L":"alt","Caps_Lock":"caps_lock","Escape":"esc","space":"space","Prior":"page_up","Next":"page_down","End":"end","Home":"home","Left":"left","Up":"up","Right":"right","Down":"down","Delete":"delete","Super_L":"cmd"}
        CH = {"semicolon":";","equal":"=","comma":",","minus":"-","period":".","slash":"/","grave":"`","bracketleft":"[","backslash":"\\","bracketright":"]","apostrophe":"'"}
        def move(x,y): ms.position=(x,y)
        def button(b,down): (ms.press if down else ms.release)([mouse.Button.left,mouse.Button.middle,mouse.Button.right][b])
        def wheel(d): ms.scroll(0,-1 if d>0 else 1)
        def key(vk,down):
            n = NAMES.get(vk)
            if not n: return
            k = getattr(keyboard.Key, MAC.get(n, n.lower()), None) or CH.get(n, n)
            (kb.press if down else kb.release)(k)
        def type_text(s): kb.type(s)
    else:
        _d = None
        def _x(kind, detail=0, **kw):
            global _d
            from Xlib import display
            from Xlib.ext import xtest
            _d = _d or display.Display()
            xtest.fake_input(_d, kind, detail, **kw); _d.sync()
        def move(x,y): _x(6, x=x, y=y)
        def button(b,down): _x(4 if down else 5, b+1)
        def wheel(d):
            for k in (4,5): _x(k, 5 if d>0 else 4)
        def _code(sym):
            global _d
            from Xlib import display
            _d = _d or display.Display()
            return _d.keysym_to_keycode(sym)
        def key(vk,down):
            from Xlib import XK
            if vk in NAMES: _x(2 if down else 3, _code(XK.string_to_keysym(NAMES[vk])))
        def type_text(s):
            # tanpa xdotool: pinjam satu keycode kosong lalu petakan tiap karakter ke situ
            global _d
            import time
            from Xlib import display
            _d = _d or display.Display()
            lo, hi = _d.display.info.min_keycode, _d.display.info.max_keycode
            table = _d.get_keyboard_mapping(lo, hi - lo + 1)
            spare = next((lo + i for i in range(len(table) - 1, -1, -1) if not any(table[i])), None)
            if spare is None: return print("[!] Tidak ada keycode kosong untuk mengetik")
            try:
                for c in s:
                    n = {"\n": 0xff0d, "\t": 0xff09}.get(c) or (ord(c) if ord(c) < 256 else 0x01000000 + ord(c))
                    _d.change_keyboard_mapping(spare, [[n, n]]); _d.sync(); time.sleep(0.012)
                    _x(2, spare); _x(3, spare); time.sleep(0.012)
            finally:
                _d.change_keyboard_mapping(spare, [[0, 0]]); _d.sync()

# GNOME Wayland: XTest tidak menjangkau aplikasi Wayland, jadi input lewat Mutter
wl = None
if sys.platform.startswith("linux"):
    from wayland import Wayland, is_wayland
    if is_wayland():
        from Xlib import XK
        wl = Wayland()
        def move(x, y): wl.send("move", float(x), float(y))
        def button(b, down): wl.send("button", (0x110, 0x112, 0x111)[b], down)
        def wheel(d): wl.send("wheel", 0, 1 if d > 0 else -1)
        def key(vk, down):
            if vk in NAMES: wl.send("key", XK.string_to_keysym(NAMES[vk]), down)
        def type_text(s):
            for c in s:
                n = {"\n": 0xff0d, "\t": 0xff09}.get(c) or (ord(c) if ord(c) < 256 else 0x01000000 + ord(c))
                wl.send("key", n, True); wl.send("key", n, False)
