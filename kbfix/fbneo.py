"""Auto mapper: writes the virtual pads into FBNeo's per-game input config (Fightcade).

No Windows or Qt code here, so it can be tested. FBNeo stores a joystick input as
0x4000 | joystick << 8 | code. Codes, as FBNeo reads an Xbox 360 pad through DirectInput:
0x00-0x03 left stick left/right/up/down, 0x04 RT, 0x05 LT, 0x80 + n button n+1
(A, B, X, Y, LB, RB, Back, Start). The virtual pad sends the stick and the D-pad together.
These codes match a real Xbox pad mapped by hand in the user's own sfiii3nr1.ini.
"""
import os
import re
import shutil

GAME = "sfiii3nr1"
DEFAULT_DIR = os.path.join(os.path.expanduser("~"), "Documents", "Fightcade", "emulator", "fbneo", "config", "games")
CODES = {   # FBNeo input name (without "Pn ") -> code on the virtual pad (see winio.XBOX)
    "Coin": 0x86, "Start": 0x87, "Up": 0x02, "Down": 0x03, "Left": 0x00, "Right": 0x01,
    "Weak Punch": 0x82, "Medium Punch": 0x83, "Strong Punch": 0x85,
    "Weak Kick": 0x80, "Medium Kick": 0x81, "Strong Kick": 0x04,
    "3x Punch": 0x84, "3x Kick": 0x05,          # LB, LT: not sent by the fixer, a real pad can use them
}
LINE = re.compile(r'^(input|macro)(\s+)"P([12]) ([^"]+)"(\s+)\S+(\s+\S+)?\s*$')


def remap(text, joys):
    """joys: {1: joystick number or None, 2: ...}. None leaves that player as it is."""
    out = []
    for line in text.splitlines():
        m = LINE.match(line)
        if m and joys.get(int(m.group(3))) is not None and m.group(4) in CODES:
            code = 0x4000 | joys[int(m.group(3))] << 8 | CODES[m.group(4)]
            name = f'"P{m.group(3)} {m.group(4)}"'
            line = f'{m.group(1)}{m.group(2)}{name}{m.group(5)}switch 0x{code:04X}'
        out.append(line)
    return "\n".join(out) + "\n"


def ini_path(folder=DEFAULT_DIR, game=GAME):
    return os.path.join(folder, game + ".ini")


def apply(joys, folder=DEFAULT_DIR, game=GAME):
    """Back up once (.ini.kbfix-backup), then write the new mapping. Returns the ini path."""
    path = ini_path(folder, game)
    with open(path, encoding="utf-8", errors="replace") as f:
        text = f.read()
    backup = path + ".kbfix-backup"
    if not os.path.exists(backup):
        shutil.copy2(path, backup)
    with open(path, "w", encoding="utf-8") as f:
        f.write(remap(text, joys))
    return path


def restore(folder=DEFAULT_DIR, game=GAME):
    """Put back the mapping from before the first auto map. False if there is no backup."""
    path = ini_path(folder, game)
    backup = path + ".kbfix-backup"
    if not os.path.exists(backup):
        return False
    shutil.copy2(backup, path)
    return True
