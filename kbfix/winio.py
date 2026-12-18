"""Windows side: low-level keyboard hook in, virtual Xbox 360 pad (ViGEm) out."""
import ctypes
import threading
import time
from ctypes import wintypes

from .core import Stick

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

# GameCube-free, fight stick style mapping onto an Xbox pad (set the same in Fightcade/FBNeo once)
XBOX = {"LP": "X", "MP": "Y", "HP": "RIGHT_SHOULDER", "LK": "A", "MK": "B", "HK": "RT",
        "START": "START", "COIN": "BACK"}


def make_stick(cfg):
    return Stick(cfg["layout"], cfg.get("socd_x", "neutral"), cfg.get("socd_y", "up"),
                 cfg.get("tournament", False))


class Fixer:
    """Owns the hook thread and the pad. `on_change` is called (from other threads) after every update."""

    def __init__(self, cfg, on_change=None):
        self.cfg = cfg
        self.on_change = on_change or (lambda: None)
        self.enabled = True
        self.lock = threading.RLock()
        self.stick = make_stick(cfg)
        self.out = (0, 0, frozenset())
        self.pad = None
        self.thread_id = None
        self.wake = threading.Event()
        self.running = False
        self.log = []               # (ms, text) of key events for the tester
        self.raw = set()            # every key the keyboard reports as held, mapped or not

    def reconfigure(self, cfg):
        with self.lock:
            self.cfg = cfg
            self.stick = make_stick(cfg)
            self.send(self.now())

    @staticmethod
    def now():
        return time.perf_counter() * 1000

    # ---------- output ----------
    def send(self, t):
        x, y, btn = out = self.stick.output(t) if self.enabled else (0, 0, frozenset())
        if out == self.out:
            return
        self.out = out
        if self.pad:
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
            r = self.pad.report
            r.wButtons, r.bRightTrigger, r.bLeftTrigger = mask, rt, 0
            self.pad.update()
        self.on_change()

    # ---------- keyboard ----------
    def _hook(self, code, wp, lp):
        if code == 0:
            k = ctypes.cast(lp, ctypes.POINTER(KBD)).contents
            if not k.flags & LLKHF_INJECTED:
                down = wp in (0x100, 0x104)
                t = self.now()
                (self.raw.add if down else self.raw.discard)(k.vk)
                if down and k.vk == PAUSE_KEY and k.vk not in self._rep:
                    self.enabled = not self.enabled
                    with self.lock:
                        self.send(t)
                if down:
                    self._rep.add(k.vk)
                else:
                    self._rep.discard(k.vk)
                if self.enabled and self.stick.handles(k.vk):
                    with self.lock:
                        self.stick.key(k.vk, down, t)
                        self.send(t)
                    self.wake.set()
                    return 1                    # the game must not also see the raw key
                self.on_change()
        return u32.CallNextHookEx(None, code, wp, lp)

    def _hook_loop(self):
        self._rep = set()
        self.thread_id = k32.GetCurrentThreadId()
        self._proc = HOOKPROC(self._hook)
        self.hook = u32.SetWindowsHookExW(13, self._proc, None, 0)
        msg = wintypes.MSG()
        while u32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
            pass
        u32.UnhookWindowsHookEx(self.hook)

    def _timer_loop(self):
        """Fires kara second presses on time (1 ms resolution)."""
        ctypes.WinDLL("winmm").timeBeginPeriod(1)
        while self.running:
            with self.lock:
                due = self.stick.next_due(self.now())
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

    def start(self):
        import vgamepad as vg
        self.pad = vg.VX360Gamepad()
        self.running = True
        threading.Thread(target=self._hook_loop, daemon=True).start()
        threading.Thread(target=self._timer_loop, daemon=True).start()

    def stop(self):
        self.running = False
        self.wake.set()
        if self.thread_id:
            u32.PostThreadMessageW(self.thread_id, 0x12, 0, 0)     # WM_QUIT
        if self.pad:
            self.pad.reset()
            self.pad.update()
