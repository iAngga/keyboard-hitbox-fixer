"""Keyboard -> fight stick logic. No Windows or Qt here, so it can be tested.

A layout maps a key (Windows virtual-key code) to one action:
- a direction: "left", "right", "up", "down"
- one or more buttons: "LP", "LP+LK" (a combo key: one finger, several buttons)
- a kara key: {"kara": [first, then], "frames": n} presses `first`, then adds `then` n frames later,
  and holds both while the key is down. Example: MK, then LP+LK one frame later.

SOCD (left and right held together, or up and down):
- left/right: "neutral" (both cancel) or "last" (the newest wins)
- up/down: "up" (up wins, hitbox standard), "neutral" or "last"

Tournament mode: combo keys and kara keys are macros, so they are still captured (hidden from
the game) but send nothing.
"""
FRAME_MS = 1000 / 59.6       # CPS3 runs a little under 60 Hz
BUTTONS = ("LP", "MP", "HP", "LK", "MK", "HK", "START", "COIN")
DIRS = ("left", "right", "up", "down")


def parse(action):
    """Action from the config -> ("dir", name) | ("btn", frozenset) | ("kara", first, then, ms)."""
    if isinstance(action, dict):
        first, then = (frozenset(a.split("+")) for a in action["kara"])
        return ("kara", first, then, float(action.get("frames", 1)) * FRAME_MS)
    if action in DIRS:
        return ("dir", action)
    return ("btn", frozenset(action.split("+")))


def is_macro(action):
    """True for combo keys and kara keys: one key, several buttons. Not allowed in most tournaments."""
    a = parse(action)
    return a[0] == "kara" or (a[0] == "btn" and len(a[1]) > 1)


class Stick:
    def __init__(self, layout, socd_x="neutral", socd_y="up", tournament=False):
        self.tournament = tournament
        self.raw_layout = {int(k): v for k, v in layout.items()}     # as written in the config
        self.layout = {int(k): ("off",) if tournament and is_macro(v) else parse(v) for k, v in layout.items()}
        self.socd_x, self.socd_y = socd_x, socd_y
        self.held = {}              # vk -> time pressed (ms)
        self.most = 0               # most keys held at once since reset

    def handles(self, vk):
        return vk in self.layout

    def key(self, vk, down, t):
        if down:
            self.held.setdefault(vk, t)
            self.most = max(self.most, len(self.held))
        else:
            self.held.pop(vk, None)

    def _axis(self, neg, pos, rule, prefer):
        times = {d: max((t for vk, t in self.held.items() if self.layout.get(vk) == ("dir", d)), default=None)
                 for d in (neg, pos)}
        a, b = times[neg] is not None, times[pos] is not None
        if a and b:
            if rule == "last":
                return -1 if times[neg] > times[pos] else 1
            if rule == prefer:
                return 1
            return 0
        return -1 if a else 1 if b else 0

    def output(self, t):
        """(x, y, buttons) at time t. y: 1 = up."""
        x = self._axis("left", "right", self.socd_x, None)
        y = self._axis("down", "up", self.socd_y, "up")
        btn = set()
        for vk, t0 in self.held.items():
            a = self.layout[vk]
            if a[0] == "btn":
                btn |= a[1]
            elif a[0] == "kara":
                btn |= a[1]
                if t - t0 >= a[3]:
                    btn |= a[2]
        return x, y, frozenset(btn)

    def next_due(self, t):
        """When a kara key will add its second press, or None."""
        due = [t0 + a[3] for vk, t0 in self.held.items()
               if (a := self.layout[vk])[0] == "kara" and t0 + a[3] > t]
        return min(due) if due else None


def combo(text):
    """"hp + lk+LP" -> "LP+HP+LK" (fixed order), or None if a part is not a button."""
    parts = {p.strip().upper() for p in text.split("+") if p.strip()}
    if not parts or not parts <= set(BUTTONS):
        return None
    return "+".join(b for b in BUTTONS if b in parts)


def keys_for(layout, buttons):
    """Keys (vk) that press exactly one of `buttons` each: the keys a player holds for that chord."""
    want = set(buttons)
    return [int(vk) for vk, a in layout.items()
            if isinstance(a, str) and a in want]


def poll_estimate(gaps_ms):
    """Keyboard report rate (Hz) from gaps between key changes while mashing, or None.

    Two changes in one USB report arrive together (gap ~0); separate reports are at least one
    poll apart. The smallest real gap is about one poll interval.
    """
    real = sorted(g for g in gaps_ms if g > 0.4)
    if len(real) < 8:
        return None
    interval = real[len(real) // 20]          # near the smallest, but not one odd sample
    for hz, ms in ((1000, 1.0), (500, 2.0), (250, 4.0), (125, 8.0)):
        if interval <= ms * 1.4:
            return hz
    return round(1000 / interval)


CTRL, ALT, F8 = {0x11, 0xA2, 0xA3}, {0x12, 0xA4, 0xA5}, 0x77


def is_panic(vk, held):
    """Ctrl+Alt+F8: the panic key. `held` = keys held down, from any keyboard."""
    return vk == F8 and bool(CTRL & held) and bool(ALT & held)


def stalled(now, beat, limit):
    """Watchdog rule: the input loop missed its heartbeat for longer than `limit` seconds.
    beat 0 = not started yet, beat < 0 = stopped on purpose."""
    return beat > 0 and now - beat > limit


ARROWS = {(0, 0): "·", (-1, 0): "←", (1, 0): "→", (0, 1): "↑", (0, -1): "↓",
          (-1, 1): "↖", (1, 1): "↗", (-1, -1): "↙", (1, -1): "↘"}


def history_rows(changes, now, limit=16):
    """Input history like a training mode, newest first.

    changes: [(t, (x, y, buttons))] in time order, one per change of what the game gets.
    Returns [(arrow, "LP MK", frames held)], frames counted at the CPS3 rate (at least 1).
    """
    rows = []
    for i in range(len(changes) - 1, -1, -1):
        t, (x, y, btn) = changes[i]
        end = changes[i + 1][0] if i + 1 < len(changes) else now
        frames = max(1, round((end - t) / FRAME_MS))
        rows.append((ARROWS[(x, y)], " ".join(b for b in BUTTONS if b in btn), frames))
        if len(rows) >= limit:
            break
    return rows


def frame_of(t, t0):
    """CPS3 frame number of time t (ms), counted from t0."""
    return int((t - t0) // FRAME_MS)


def match_devices(saved, hwids):
    """Find each player's keyboard again after a restart.

    saved: per player {"dev": n, "hwid": s} or None. hwids: {dev: hwid} of keyboards plugged in now.
    Same slot and same hardware id wins; else the first free slot with that hardware id
    (two identical keyboards share an id, so the slot breaks the tie). Returns per player dev or None.
    """
    out, used = [None] * len(saved), set()
    for i, s in enumerate(saved):
        if s and hwids.get(s.get("dev")) == s.get("hwid"):
            out[i] = s["dev"]
            used.add(s["dev"])
    for i, s in enumerate(saved):
        if s and out[i] is None:
            free = [d for d in sorted(hwids) if d not in used and hwids[d] == s.get("hwid")]
            if free:
                out[i] = free[0]
                used.add(free[0])
    return out


DEFAULT_LAYOUT = {   # hitbox style for 3rd Strike (Fightcade, FBNeo sfiii3nr1); VK codes; same for P1 and P2
    0x41: "left", 0x53: "down", 0x44: "right", 0x20: "up",           # A S D Space
    0x4A: "LP", 0x4B: "MP", 0x4C: "HP", 0xBA: "LP+MP+HP",            # J K L ;   (; = 3P, macro)
    0x4E: "LK", 0x4D: "MK", 0xBC: "HK", 0xBE: "LK+MK+HK",            # N M , .   (. = 3K, macro)
    0x0D: "START", 0x08: "COIN",                                     # Enter, Backspace
}
SF5_LAYOUT = dict(DEFAULT_LAYOUT)   # Street Fighter V: same keys; ; = V-Skill (MP+MK), . = V-Trigger (HP+HK), macros
SF5_LAYOUT.update({0xBA: "MP+MK", 0xBE: "HP+HK"})
GAMES = {           # name: default layout for that game
    "3rd Strike (Fightcade)": DEFAULT_LAYOUT,
    "Street Fighter V": SF5_LAYOUT,
}
