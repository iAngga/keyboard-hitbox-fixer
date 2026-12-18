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
    0x4A: "LP", 0x4B: "MP", 0x4C: "HP",                              # J K L
    0x4E: "LK", 0x4D: "MK", 0xBC: "HK",                              # N M ,
    0x50: "LP+LK",                                                   # P: throw on one key (macro)
    0xBA: {"kara": ["MK", "LP+LK"], "frames": 1},                    # ; : kara throw (macro)
    0xDB: "HP+HK",                                                   # [ : taunt, Personal Action (macro)
    0x0D: "START", 0x08: "COIN",                                     # Enter, Backspace
}
