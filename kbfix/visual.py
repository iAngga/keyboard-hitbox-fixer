"""Live picture of one player: a hitbox, or the keyboard with its mapped keys.

Reads the player's Pad (what the game gets) and the keys held on its Stick. Draws only; no input logic.
"""
from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QPainter, QPen
from PySide6.QtWidgets import QHBoxLayout, QSizePolicy, QVBoxLayout, QWidget

from .core import history_rows

BG, KEY, LINE, FG, DIM, LIT_DIR, LIT_P, LIT_K = ("#0f1117", "#262b3b", "#3a4258", "#e8eaf0", "#8a90a2",
                                                 "#46c37b", "#7c6cff", "#ff8a3d")
STYLES = ("Hitbox", "Keyboard")
SHORT = {"left": "←", "right": "→", "up": "↑", "down": "↓", "START": "ST", "COIN": "CO",
         "LP+MP+HP": "3P", "LK+MK+HK": "3K", "LP+LK": "TH"}
ROWS = [  # keyboard style: (label, vk, width in key units)
    [(c, ord(c), 1) for c in "QWERTYUIOP"] + [("[", 0xDB, 1), ("]", 0xDD, 1), ("Bksp", 0x08, 1.6)],
    [(c, ord(c), 1) for c in "ASDFGHJKL"] + [(";", 0xBA, 1), ("'", 0xDE, 1), ("Enter", 0x0D, 1.9)],
    [(c, ord(c), 1) for c in "ZXCVBNM"] + [(",", 0xBC, 1), (".", 0xBE, 1), ("/", 0xBF, 1)],
    [("Space", 0x20, 6)],
]
ROW_SHIFT = (0, 0.3, 0.7, 3.2)


def short(action):
    if isinstance(action, dict):
        return "kara"
    return SHORT.get(action, action)


class PlayerView(QWidget):
    """`source()` returns (pad, fixer) or (None, None) when the player is not active."""

    def __init__(self, title, source, style="Hitbox"):
        super().__init__()
        self.title, self.source, self.style = title, source, style
        self.setMinimumSize(360, 190)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)

    def set_style(self, style):
        self.style = style
        self.update()

    def _state(self):
        pad, fx = self.source()
        if pad is None:
            return None
        with fx.lock:
            held = list(pad.stick.held)
            actions = {vk: a for vk, a in pad.stick.raw_layout.items()}
        return pad.out, held, actions

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.fillRect(self.rect(), QColor(BG))
        p.setPen(QColor(DIM))
        p.setFont(QFont("Segoe UI", 9, QFont.Bold))
        p.drawText(QRectF(6, 2, 200, 18), Qt.AlignLeft, self.title)
        st = self._state()
        if st is None:
            p.drawText(self.rect(), Qt.AlignCenter, "Not active")
            return
        (self._hitbox if self.style == "Hitbox" else self._keyboard)(p, *st)

    # ---- hitbox ----
    def _hitbox(self, p, out, held, actions):
        x, y, btn = out
        held_multi = {a for vk in held if isinstance(a := actions.get(vk), str) and "+" in a}
        s = min(self.width() / 360, self.height() / 190)
        ox = (self.width() - 360 * s) / 2

        def dot(cx, cy, r, text, on, color):
            c = QPointF(ox + cx * s, (cy + 10) * s)
            p.setPen(QPen(QColor(color if on else LINE), 2))
            p.setBrush(QColor(color) if on else QColor(KEY))
            p.drawEllipse(c, r * s, r * s)
            p.setPen(QColor(BG if on else FG))
            p.setFont(QFont("Segoe UI", max(6, int(9 * s)), QFont.Bold))
            p.drawText(QRectF(c.x() - r * s, c.y() - r * s, 2 * r * s, 2 * r * s), Qt.AlignCenter, text)

        dot(40, 70, 19, "←", x < 0, LIT_DIR)
        dot(86, 58, 19, "↓", y < 0, LIT_DIR)
        dot(132, 70, 19, "→", x > 0, LIT_DIR)
        dot(150, 140, 23, "↑", y > 0, LIT_DIR)
        for i, (b, k) in enumerate((("LP", "LK"), ("MP", "MK"), ("HP", "HK"))):
            cx = 200 + i * 44
            dot(cx, 52 - (6 if i else 0), 18, b, b in btn, LIT_P)
            dot(cx, 102 - (6 if i else 0), 18, k, k in btn, LIT_K)
        dot(332, 46, 16, "3P", "LP+MP+HP" in held_multi, LIT_P)
        dot(332, 96, 16, "3K", "LK+MK+HK" in held_multi, LIT_K)
        dot(250, 150, 11, "ST", "START" in btn, DIM)
        dot(280, 150, 11, "CO", "COIN" in btn, DIM)

    # ---- keyboard ----
    def _keyboard(self, p, out, held, actions):
        units = 13.6
        u = min(self.width() / (units + 0.4), (self.height() - 22) / 4.4)
        held = set(held)
        for r, row in enumerate(ROWS):
            cx = (0.2 + ROW_SHIFT[r]) * u
            for label, vk, w in row:
                rect = QRectF(cx + 2, 22 + r * 1.05 * u, w * u - 4, u - 4)
                a = actions.get(vk)
                on = vk in held
                color = LIT_DIR if a in ("left", "right", "up", "down") else LIT_K if (
                    isinstance(a, str) and "K" in a) else LIT_P
                p.setPen(QPen(QColor(color if a else LINE), 2 if a else 1))
                p.setBrush(QColor(color) if on else QColor(KEY if a else BG))
                p.drawRoundedRect(rect, 5, 5)
                p.setPen(QColor(BG if on else (FG if a else DIM)))
                p.setFont(QFont("Segoe UI", max(6, int(u / 5))))
                p.drawText(rect.adjusted(4, 2, 0, 0), Qt.AlignLeft | Qt.AlignTop, label)
                if a:
                    p.setFont(QFont("Segoe UI", max(6, int(u / 4)), QFont.Bold))
                    p.drawText(rect.adjusted(0, 0, -4, -2), Qt.AlignRight | Qt.AlignBottom, short(a))
                cx += w * u


class HistoryView(QWidget):
    """Training-mode style input history of one player: direction, buttons, frames held. Newest on top."""

    def __init__(self, source, rows=12, compact=False):
        super().__init__()
        self.source, self.rows, self.compact = source, rows, compact
        self.line = 15 if compact else 18
        self.setMinimumSize(150, self.line * rows + 8)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)

    def paintEvent(self, _):
        p = QPainter(self)
        if not self.compact:
            p.fillRect(self.rect(), QColor(BG))
        pad, fx = self.source()
        if pad is None:
            return
        rows = history_rows(list(pad.history), fx.now(), self.rows)
        p.setFont(QFont("Consolas", 9 if self.compact else 10, QFont.Bold))
        for i, (arrow, btn, frames) in enumerate(rows):
            y = 4 + i * self.line
            p.setPen(QColor(DIM))
            p.drawText(QRectF(4, y, 34, self.line), Qt.AlignRight | Qt.AlignVCenter, str(min(frames, 999)))
            p.setPen(QColor(LIT_DIR))
            p.drawText(QRectF(44, y, 20, self.line), Qt.AlignCenter, arrow)
            x = 70
            for b in btn.split():
                p.setPen(QColor(LIT_K if "K" in b else LIT_P if b[-1] == "P" else FG))
                p.drawText(QRectF(x, y, 30, self.line), Qt.AlignLeft | Qt.AlignVCenter, b)
                x += 28


class Overlay(QWidget):
    """Small always-on-top window over the game: hitbox and input history per player. Drag to move.
    Works over windowed or borderless FBNeo, not over exclusive fullscreen."""

    def __init__(self, source, players=2, on_moved=None):
        super().__init__(None, Qt.Tool | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint |
                         Qt.WindowDoesNotAcceptFocus)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.on_moved = on_moved or (lambda pos: None)
        self.views = []
        row = QHBoxLayout(self)
        row.setContentsMargins(8, 8, 8, 8)
        for i in range(players):
            col = QVBoxLayout()
            pv = PlayerView(f"P{i + 1}", lambda i=i: source(i), "Hitbox")
            pv.setMinimumSize(240, 128)
            hv = HistoryView(lambda i=i: source(i), rows=10, compact=True)
            col.addWidget(pv)
            col.addWidget(hv)
            row.addLayout(col)
            self.views += [pv, hv]
        self._drag = None

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(15, 17, 23, 200))
        p.drawRoundedRect(QRectF(self.rect()), 10, 10)

    def mousePressEvent(self, e):
        self._drag = e.globalPosition().toPoint() - self.pos()

    def mouseMoveEvent(self, e):
        if self._drag is not None:
            self.move(e.globalPosition().toPoint() - self._drag)

    def mouseReleaseEvent(self, _):
        self._drag = None
        self.on_moved(self.pos())

    def tick(self):
        for v in self.views:
            v.update()
