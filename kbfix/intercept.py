"""Separate keyboards through the Interception driver (github.com/oblitum/Interception).

Every key stroke from every keyboard passes through this loop. Keyboards given to P1 or P2 are
kept here and drive their pad; all other keyboards' strokes are sent on at once, so typing on the
main keyboard is not affected. Keep the loop short: the main keyboard waits for it.

Needs: the driver installed once (install-interception.exe /install, then restart Windows) and
interception.dll (x64) in bin/.
"""
import ctypes
import os
import sys

from .core import is_panic, match_devices
from .watchdog import Heartbeat, start_watchdog
from .winio import LAYOUT_KEYS, PAUSE_KEY, Fixer, Pad, make_stick

# a release build (PyInstaller) keeps data/ next to the exe
ROOT = os.path.dirname(sys.executable) if getattr(sys, "frozen", False) else os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DLL_PATHS = [os.path.join(ROOT, "bin", "interception.dll"), os.path.join(ROOT, "interception.dll")]
KEYBOARDS = range(1, 11)        # Interception devices 1..10 are keyboards, 11..20 mice
KEY_UP, KEY_E0, KEY_E1 = 0x1, 0x2, 0x4
FILTER_ALL, FILTER_NONE = 0xFFFF, 0x0000
STROKE = ctypes.c_ubyte * 20    # size of InterceptionStroke (the mouse stroke, the larger one)
PRED = ctypes.CFUNCTYPE(ctypes.c_int, ctypes.c_int)
u32 = ctypes.WinDLL("user32")
u32.MapVirtualKeyW.argtypes = [ctypes.c_uint, ctypes.c_uint]


class KeyStroke(ctypes.Structure):
    _fields_ = [("code", ctypes.c_ushort), ("state", ctypes.c_ushort), ("information", ctypes.c_uint)]


def find_dll():
    return next((p for p in DLL_PATHS if os.path.exists(p)), None)


class Interception:
    def __init__(self):
        path = find_dll()
        if not path:
            raise RuntimeError("interception.dll not found. Put the x64 interception.dll in the bin folder.")
        d = self.dll = ctypes.CDLL(path)
        d.interception_create_context.restype = ctypes.c_void_p
        d.interception_destroy_context.argtypes = [ctypes.c_void_p]
        d.interception_set_filter.argtypes = [ctypes.c_void_p, PRED, ctypes.c_ushort]
        d.interception_wait_with_timeout.argtypes = [ctypes.c_void_p, ctypes.c_ulong]
        d.interception_receive.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_void_p, ctypes.c_uint]
        d.interception_send.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_void_p, ctypes.c_uint]
        d.interception_get_hardware_id.restype = ctypes.c_uint
        d.interception_get_hardware_id.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_void_p, ctypes.c_uint]
        self.ctx = d.interception_create_context()
        if not self.ctx:
            raise RuntimeError("The Interception driver is not installed (or Windows was not restarted after "
                               "installing it).")
        self._pred = PRED(lambda dev: 1 if dev in KEYBOARDS else 0)
        self.buf = STROKE()

    def capture(self, on):
        self.dll.interception_set_filter(self.ctx, self._pred, FILTER_ALL if on else FILTER_NONE)

    def wait(self, ms):
        return self.dll.interception_wait_with_timeout(self.ctx, ms)

    def receive(self, dev):
        """KeyStroke of the next stroke (the raw bytes stay in self.buf for send), or None."""
        if self.dll.interception_receive(self.ctx, dev, ctypes.byref(self.buf), 1) > 0:
            return KeyStroke.from_buffer_copy(bytes(self.buf)[:8])
        return None

    def send_on(self, dev):
        self.dll.interception_send(self.ctx, dev, ctypes.byref(self.buf), 1)

    def hwid(self, dev):
        buf = ctypes.create_string_buffer(1024)
        n = self.dll.interception_get_hardware_id(self.ctx, dev, buf, 1024)
        return buf.raw[:n].decode("utf-16-le", "replace").split("\0")[0] if n else ""

    def keyboards(self):
        """{dev: hardware id} of keyboards plugged in now."""
        return {d: h for d in KEYBOARDS if (h := self.hwid(d))}

    def close(self):
        if self.ctx:
            self.capture(False)
            self.dll.interception_destroy_context(self.ctx)
            self.ctx = None


def scan_to_vk(code, state):
    return u32.MapVirtualKeyW(code | (0xE000 if state & KEY_E0 else 0), 3)    # MAPVK_VSC_TO_VK_EX


class MultiFixer(Fixer):
    """P1 and P2, each on its own keyboard. Other keyboards are left alone."""
    players = 2

    def __init__(self, cfg, on_change=None):
        super().__init__(cfg, on_change)
        self.ic = Interception()                # raises if the driver or dll is missing
        self.hwids = self.ic.keyboards()
        self.devs = match_devices(self._saved(), self.hwids)
        self.mods = set()                       # Ctrl/Alt held on any keyboard, for the panic key
        self.assigning = None                   # player index waiting for "press a key on your keyboard"
        self.last_assigned = None

    def _saved(self):
        s = list(self.cfg.get("players") or [])
        return (s + [None, None])[:2]

    def assign(self, player, dev):
        """Give keyboard `dev` to `player`, and take it from the other player."""
        with self.lock:
            self.devs = [None if d == dev else d for d in self.devs]
            self.devs[player] = dev
            saved = self._saved()
            saved = [None if s and s.get("dev") == dev else s for s in saved]
            saved[player] = {"dev": dev, "hwid": self.hwids.get(dev, "")}
            self.cfg["players"] = saved
            self._release(player)

    def unassign(self, player):
        with self.lock:
            self.devs[player] = None
            saved = self._saved()
            saved[player] = None
            self.cfg["players"] = saved
            self._release(player)

    def _plugged_in(self, dev):
        """A keyboard we have not seen: a player's keyboard plugged back in takes its place again."""
        self.hwids = self.ic.keyboards()
        found = match_devices(self._saved(), self.hwids)
        with self.lock:
            for i, d in enumerate(found):
                if self.devs[i] is None and d is not None and d not in self.devs:
                    self.devs[i] = d
        self.on_change()

    def _release(self, player):
        p = self.pads[player]
        p.stick = make_stick(self.cfg, LAYOUT_KEYS[player])
        self.raw.clear()
        self.send(self.now())

    def _input_loop(self):
        ic = self.ic
        ic.capture(True)
        held_pause, mods = set(), self.mods
        beat = self.beat
        while self.running:
            beat.tick()
            dev = ic.wait(50)
            if dev <= 0:
                continue
            k = ic.receive(dev)
            if k is None:
                continue
            down = not k.state & KEY_UP
            vk = scan_to_vk(k.code, k.state)
            if dev not in self.hwids:
                self._plugged_in(dev)
            player = self.devs.index(dev) if dev in self.devs else None
            if self.assigning is not None and down:
                if dev not in self.hwids:
                    self.hwids = ic.keyboards()
                self.assign(self.assigning, dev)
                self.last_assigned, self.assigning = (self.assigning, dev), None
                self.on_change()
                continue                        # the key that picked the keyboard is not typed
            if vk in (0x11, 0x12, 0xA2, 0xA3, 0xA4, 0xA5):
                (mods.add if down else mods.discard)(vk)
            if vk == PAUSE_KEY:
                if down and dev not in held_pause:
                    if is_panic(vk, mods):
                        self.panic()
                        ic.send_on(dev)
                        continue
                    self.toggle()
                (held_pause.add if down else held_pause.discard)(dev)
            if player is None or not self.enabled:
                ic.send_on(dev)                 # main keyboard: straight through
                continue
            if k.code in (0x2A, 0x36) and k.state & KEY_E0:
                continue                        # fake shift some keyboards add around arrows
            t = self.now()
            self.note(t, player, vk, down, self.raw)
            (self.raw.add if down else self.raw.discard)(vk)
            stick = self.pads[player].stick
            if stick.handles(vk):
                with self.lock:
                    stick.key(vk, down, t)
                    self.send(t)
                self.lat.append(self.now() - t)
                self.wake.set()
            self.on_change()                    # unmapped keys of a controller keyboard are dropped too

    def capture(self, on):
        self.mods.clear()               # Ctrl/Alt let go while released were never seen
        self.ic.capture(on)

    def start(self):
        self.beat = Heartbeat()
        self.watchdog = start_watchdog()
        super().start()

    def stop(self):
        self.beat.stop()                # tell the watchdog this is on purpose
        if getattr(self, "watchdog", None):   # a restart (mode or controller type) makes a new one
            self.watchdog.terminate()
            self.watchdog = None
        super().stop()
        if getattr(self, "_in", None):
            self._in.join(0.5)          # the loop waits at most 50 ms; never close the context under it
        self.ic.close()
