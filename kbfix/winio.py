"""Windows side: keys in, virtual Xbox 360 pads (ViGEm) out.

Two ways to read keys:
- HookFixer: one keyboard, low-level hook, one pad (P1). No driver needed, but every keyboard counts.
- MultiFixer (intercept.py): Interception driver, each keyboard is told apart. Keyboards given to P1/P2
  drive their own pad; every other keyboard types as normal.
"""
import ctypes
import threading
from collections import deque
import time
from ctypes import wintypes

from .core import Stick, is_panic

u32 = ctypes.WinDLL("user32", use_last_error=True)
k32 = ctypes.WinDLL("kernel32", use_last_error=True)
LRESULT = ctypes.c_ssize_t
HOOKPROC = ctypes.WINFUNCTYPE(LRESULT, ctypes.c_int, wintypes.WPARAM, wintypes.LPARAM)
u32.SetWindowsHookExW.restype = wintypes.HHOOK
u32.SetWindowsHookExW.argtypes = [ctypes.c_int, HOOKPROC, wintypes.HINSTANCE, wintypes.DWORD]
u32.CallNextHookEx.restype = LRESULT
u32.CallNextHookEx.argtypes = [wintypes.HHOOK, ctypes.c_int, wintypes.WPARAM, wintypes.LPARAM]
u32.UnhookWindowsHookEx.argtypes = [wintypes.HHOOK]
u32.PostThreadMessageW.argtypes = [wintypes.DWORD, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]


class KBD(ctypes.Structure):
    _fields_ = [("vk", wintypes.DWORD), ("scan", wintypes.DWORD), ("flags", wintypes.DWORD),
                ("time", wintypes.DWORD), ("extra", ctypes.c_size_t)]


LLKHF_INJECTED = 0x10
PAUSE_KEY = 0x77            # F8 turns the fixer on and off

# Fight stick style mapping onto an Xbox pad (map it the same in Fightcade/FBNeo once)
XBOX = {"LP": "X", "MP": "Y", "HP": "RIGHT_SHOULDER", "LK": "A", "MK": "B", "HK": "RT",
        "START": "START", "COIN": "BACK"}
LAYOUT_KEYS = ("layout", "p2_layout")      # config key of each player's layout
# Same buttons on a DualShock 4 (games that read PlayStation pads natively, for example Street Fighter V)
DS4 = {"LP": "SQUARE", "MP": "TRIANGLE", "HP": "SHOULDER_RIGHT", "LK": "CROSS", "MK": "CIRCLE",
       "HK": "TRIGGER_RIGHT", "START": "OPTIONS", "COIN": "SHARE"}
PAD_TYPES = ("Xbox 360", "DualShock 4")


def make_stick(cfg, key="layout"):
    return Stick(cfg.get(key) or cfg["layout"], cfg.get("socd_x", "neutral"), cfg.get("socd_y", "up"),
                 cfg.get("tournament", False))


class Pad:
    """One player: a Stick and the virtual pad it drives."""

    def __init__(self, stick, kind="Xbox 360"):
        self.stick, self.kind = stick, kind
        self.out = (0, 0, frozenset())
        self.vg = None
        self.history = deque(maxlen=64)     # (t, out) of every change the game gets

    def open(self):
        import vgamepad as vg
        self.vg = vg.VDS4Gamepad() if self.kind == "DualShock 4" else vg.VX360Gamepad()

    def slot(self):
        """XInput slot of this pad (0-3), or None if it has none yet."""
        if self.kind != "Xbox 360":
            return None                     # a DualShock 4 has no XInput slot
        try:
            return self.vg.get_index() - 1 if self.vg else None   # ViGEm user index is 1-based
        except Exception:
            return None

    def send(self, t, enabled):
        """Push the current state to the pad. True if it changed."""
        x, y, btn = out = self.stick.output(t) if enabled else (0, 0, frozenset())
        if out == self.out:
            return False
        self.out = out
        self.history.append((t, out))
        if self.vg and self.kind == "DualShock 4":
            self._send_ds4(x, y, btn)
        elif self.vg:
            import vgamepad as vg
            B = vg.XUSB_BUTTON
            mask = 0
            for d, flag in ((x < 0, B.XUSB_GAMEPAD_DPAD_LEFT), (x > 0, B.XUSB_GAMEPAD_DPAD_RIGHT),
                            (y > 0, B.XUSB_GAMEPAD_DPAD_UP), (y < 0, B.XUSB_GAMEPAD_DPAD_DOWN)):
                mask |= flag if d else 0
            rt = 0
            for b in btn:
                name = XBOX[b]
                if name == "RT":
                    rt = 255
                else:
                    mask |= getattr(B, "XUSB_GAMEPAD_" + name)
            r = self.vg.report
            r.wButtons, r.bRightTrigger, r.bLeftTrigger = mask, rt, 0
            r.sThumbLX, r.sThumbLY = x * 32767, y * 32767     # stick too, so either mapping works
            self.vg.update()
        return True

    def _send_ds4(self, x, y, btn):
        import vgamepad as vg
        D = vg.DS4_DPAD_DIRECTIONS
        dpad = {(0, 1): D.DS4_BUTTON_DPAD_NORTH, (1, 1): D.DS4_BUTTON_DPAD_NORTHEAST, (1, 0): D.DS4_BUTTON_DPAD_EAST,
                (1, -1): D.DS4_BUTTON_DPAD_SOUTHEAST, (0, -1): D.DS4_BUTTON_DPAD_SOUTH,
                (-1, -1): D.DS4_BUTTON_DPAD_SOUTHWEST, (-1, 0): D.DS4_BUTTON_DPAD_WEST,
                (-1, 1): D.DS4_BUTTON_DPAD_NORTHWEST}.get((x, y), D.DS4_BUTTON_DPAD_NONE)
        g = self.vg
        g.reset()
        g.directional_pad(direction=dpad)
        g.left_joystick(x_value=min(255, 128 + x * 128), y_value=min(255, 128 - y * 128))   # DS4: 0 = up
        for b in btn:
            name = DS4[b]
            g.press_button(button=getattr(vg.DS4_BUTTONS, "DS4_BUTTON_" + name))
            if name == "TRIGGER_RIGHT":
                g.right_trigger(value=255)
        g.update()

    def close(self):
        if self.vg:
            self.vg.reset()
            self.vg.update()
            self.vg = None


class Fixer:
    """Shared part: pads, kara timer, on/off. `on_change` is called (from other threads) after every update."""
    players = 1

    def __init__(self, cfg, on_change=None):
        self.cfg = cfg
        self.on_change = on_change or (lambda: None)
        self.enabled = True
        self.released = False           # panic key pressed: every keyboard is free until turned on again
        self.lock = threading.RLock()
        self.pads = [Pad(make_stick(cfg, LAYOUT_KEYS[i]), cfg.get("pad_type", PAD_TYPES[0]))
                     for i in range(self.players)]
        self.wake = threading.Event()
        self.running = False
        self.raw = set()            # every key the keyboards report as held, mapped or not
        self.raw_most = 0
        # latency and timing, read by the window (deque appends are cheap and thread safe)
        self.t0 = self.now()
        self.lat = deque(maxlen=500)        # ms from key event to pad update (this app's own time)
        self.gaps = deque(maxlen=400)       # ms between key changes, for the polling estimate
        self.events = deque(maxlen=40)      # (t, player, vk, down) of real key changes
        self._last_ev = None

    # P1 shortcuts, used by the window
    @property
    def stick(self):
        return self.pads[0].stick

    @property
    def out(self):
        return self.pads[0].out

    def reconfigure(self, cfg):
        with self.lock:
            self.cfg = cfg
            for i, p in enumerate(self.pads):
                p.stick = make_stick(cfg, LAYOUT_KEYS[i])
            self.send(self.now())

    @staticmethod
    def now():
        return time.perf_counter() * 1000

    def send(self, t):
        changed = False
        for p in self.pads:
            changed |= p.send(t, self.enabled)
        if changed:
            self.on_change()

    def note(self, t, player, vk, down, raw):
        """Call before updating `raw`. Ignores Windows auto-repeat (a down for a key already held)."""
        if down and vk in raw:
            return False
        if self._last_ev is not None:
            self.gaps.append(t - self._last_ev)
        self._last_ev = t
        self.events.append((t, player, vk, down))
        return True

    def toggle(self):
        if self.released:
            self.released = False
            self.capture(True)
            self.enabled = True
        else:
            self.enabled = not self.enabled
        with self.lock:
            self.send(self.now())
        self.on_change()

    def panic(self):
        """Ctrl+Alt+F8: controllers to neutral and let go of every keyboard."""
        self.enabled = False
        self.released = True
        self.capture(False)
        with self.lock:
            self.send(self.now())
        self.on_change()

    def capture(self, on):
        """Take keyboards (True) or leave them all alone (False). The hook mode only needs `enabled`."""

    def _timer_loop(self):
        """Fires kara second presses on time (1 ms resolution)."""
        ctypes.WinDLL("winmm").timeBeginPeriod(1)
        while self.running:
            with self.lock:
                t = self.now()
                due = [d for p in self.pads if (d := p.stick.next_due(t)) is not None]
            due = min(due) if due else None
            wait = 0.05 if due is None else max(0.0, (due - self.now()) / 1000)
            if wait > 0.002:
                self.wake.wait(wait - 0.0015)
                self.wake.clear()
                continue
            while self.now() < (due or 0):
                pass                            # last 1-2 ms: spin for frame accuracy
            with self.lock:
                self.send(self.now())
        ctypes.WinDLL("winmm").timeEndPeriod(1)

    def _input_loop(self):
        raise NotImplementedError

    def start(self):
        for p in self.pads:                     # P1 first, so it gets the lower XInput slot
            p.open()
        self.running = True
        self._in = threading.Thread(target=self._input_loop, daemon=True)
        self._in.start()
        threading.Thread(target=self._timer_loop, daemon=True).start()

    def stop(self):
        self.running = False
        self.wake.set()
        for p in self.pads:
            p.close()


class HookFixer(Fixer):
    """One keyboard for everything: a low-level hook takes the mapped keys from every keyboard."""

    def __init__(self, cfg, on_change=None):
        super().__init__(cfg, on_change)
        self.thread_id = None
        self._rep = set()

    def _hook(self, code, wp, lp):
        if code == 0:
            k = ctypes.cast(lp, ctypes.POINTER(KBD)).contents
            if not k.flags & LLKHF_INJECTED:
                down = wp in (0x100, 0x104)
                t = self.now()
                self.note(t, 0, k.vk, down, self.raw)
                (self.raw.add if down else self.raw.discard)(k.vk)
                if down and k.vk == PAUSE_KEY and k.vk not in self._rep:
                    self.panic() if is_panic(k.vk, self._rep) else self.toggle()
                (self._rep.add if down else self._rep.discard)(k.vk)
                if self.enabled and self.stick.handles(k.vk):
                    with self.lock:
                        self.stick.key(k.vk, down, t)
                        self.send(t)
                    self.lat.append(self.now() - t)
                    self.wake.set()
                    return 1                    # the game must not also see the raw key
                self.on_change()
        return u32.CallNextHookEx(None, code, wp, lp)

    def _input_loop(self):
        self.thread_id = k32.GetCurrentThreadId()
        self._proc = HOOKPROC(self._hook)
        self.hook = u32.SetWindowsHookExW(13, self._proc, None, 0)
        msg = wintypes.MSG()
        while u32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
            pass
        u32.UnhookWindowsHookEx(self.hook)

    def stop(self):
        super().stop()
        if self.thread_id:
            u32.PostThreadMessageW(self.thread_id, 0x12, 0, 0)     # WM_QUIT


def make_fixer(cfg, on_change=None):
    """The fixer the config asks for. Raises RuntimeError if the Interception driver is missing."""
    if cfg.get("mode") == "multi":
        from .intercept import MultiFixer
        return MultiFixer(cfg, on_change)
    return HookFixer(cfg, on_change)
