"""Window: status, layout editor (press a key to bind), SOCD, live view and rollover tester."""
import json
import os
import sys

from PySide6.QtCore import QTimer, Qt, Signal, QObject
from PySide6.QtWidgets import (QApplication, QCheckBox, QComboBox, QFrame, QGridLayout, QHBoxLayout, QLabel, QMainWindow,
                               QPushButton, QScrollArea, QSpinBox, QTableWidget, QTableWidgetItem, QHeaderView,
                               QVBoxLayout, QWidget, QMessageBox)

from .core import BUTTONS, DEFAULT_LAYOUT, DIRS, is_macro
from .keynames import name

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CFG = os.path.join(ROOT, "data", "config.json")
BG, CARD, LINE, FG, DIM, ACCENT, OK, WARN = ("#0f1117", "#1e2230", "#2a3042", "#e8eaf0", "#8a90a2",
                                             "#7c6cff", "#46c37b", "#ff5a60")
QSS = f"""* {{ font-family: 'Segoe UI'; font-size: 10pt; color: {FG}; }}
QMainWindow, QWidget#root, QScrollArea, QScrollArea > QWidget > QWidget {{ background: {BG}; }}
QFrame#card {{ background: {CARD}; border: 1px solid {LINE}; border-radius: 10px; }}
QFrame#card QLabel {{ background: transparent; }}
QPushButton {{ background: {LINE}; border: none; border-radius: 7px; padding: 6px 12px; font-weight: 600; }}
QPushButton:hover {{ background: #3a4258; }}
QPushButton#primary {{ background: {ACCENT}; color: white; }}
QComboBox, QSpinBox {{ background: {BG}; border: 1px solid {LINE}; border-radius: 6px; padding: 4px 8px; }}
QTableWidget {{ background: {BG}; border: none; gridline-color: {LINE}; }}
QHeaderView::section {{ background: {CARD}; color: {DIM}; border: none; padding: 4px; }}
QLabel#h {{ color: {ACCENT}; font-weight: 700; font-size: 9pt; }}"""

ACTIONS = list(DIRS) + list(BUTTONS) + ["LP+LK (throw)", "MP+MK", "HP+HK", "LP+MP+HP (3P)", "LK+MK+HK (3K)",
                                        "Kara: button, then button", "(remove)"]


def card(title):
    f = QFrame(objectName="card")
    lay = QVBoxLayout(f)
    lay.setContentsMargins(14, 10, 14, 12)
    h = QLabel(title.upper(), objectName="h")
    lay.addWidget(h)
    return f, lay


def load_cfg():
    try:
        with open(CFG, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {"layout": {str(k): v for k, v in DEFAULT_LAYOUT.items()}, "socd_x": "neutral", "socd_y": "up"}


class Bridge(QObject):
    changed = Signal()


class Main(QMainWindow):
    def __init__(self, fixer_cls=None):
        super().__init__()
        self.setWindowTitle("Keyboard Hitbox Fixer")
        self.resize(980, 760)
        self.cfg = load_cfg()
        self.bridge = Bridge()
        self.listen = None
        from .winio import Fixer
        self.fx = (fixer_cls or Fixer)(self.cfg, self.bridge.changed.emit)
        root = QWidget(objectName="root")
        self.setCentralWidget(root)
        v = QVBoxLayout(root)
        top = QHBoxLayout()
        self.status = QLabel()
        self.status.setStyleSheet("font-size:12pt; font-weight:700;")
        top.addWidget(self.status, 1)
        self.tour = QCheckBox("Tournament mode (macros off)")
        self.tour.setToolTip("Combo keys and kara keys are macros. In tournament mode they stay hidden "
                             "from the game but send nothing.")
        self.tour.setChecked(self.cfg.get("tournament", False))
        self.tour.toggled.connect(self.set_tournament)
        top.addWidget(self.tour)
        self.toggle = QPushButton("Turn off (F8)")
        self.toggle.clicked.connect(self.flip)
        top.addWidget(self.toggle)
        v.addLayout(top)
        sa = QScrollArea(widgetResizable=True)
        inner = QWidget()
        sa.setWidget(inner)
        v.addWidget(sa, 1)
        lay = QVBoxLayout(inner)

        c, cl = card("Live")
        self.live = QLabel()
        self.live.setStyleSheet("font-family:Consolas; font-size:12pt;")
        cl.addWidget(self.live)
        lay.addWidget(c)

        c, cl = card("Rollover test")
        cl.addWidget(QLabel("Hold the keys of a move together (for example Down + Right + three punches). Every key "
                            "the keyboard really reports shows here. A key you hold that does not appear is lost "
                            "in the keyboard itself: no software can get it back, so move that button to another "
                            "key or use a combo key."))
        self.roll = QLabel()
        self.roll.setStyleSheet("font-family:Consolas; font-size:11pt;")
        self.roll.setWordWrap(True)
        cl.addWidget(self.roll)
        b = QPushButton("Reset")
        b.clicked.connect(self.roll_reset)
        cl.addWidget(b, 0, Qt.AlignLeft)
        lay.addWidget(c)

        c, cl = card("Layout")
        cl.addWidget(QLabel("Combo keys send several buttons from one key, so a 3-button move needs one key instead "
                            "of three. A kara key presses the first button, then adds the second a set number of "
                            "frames later. Kara keys and combo keys work like macros: not allowed in most "
                            "tournaments."))
        self.table = QTableWidget(0, 3)
        self.table.setHorizontalHeaderLabels(["Key", "Does", ""])
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.table.verticalHeader().hide()
        self.table.setMinimumHeight(360)
        cl.addWidget(self.table)
        row = QHBoxLayout()
        add = QPushButton("Add a key…", objectName="primary")
        add.clicked.connect(lambda: self.start_listen(None))
        row.addWidget(add)
        dflt = QPushButton("Default layout")
        dflt.clicked.connect(self.default_layout)
        row.addWidget(dflt)
        row.addStretch()
        cl.addLayout(row)
        lay.addWidget(c)

        c, cl = card("SOCD (opposite directions together)")
        g = QGridLayout()
        self.socd = {}
        for r, (k, text, opts) in enumerate((("socd_x", "Left + right", ["neutral", "last"]),
                                             ("socd_y", "Up + down", ["up", "neutral", "last"]))):
            g.addWidget(QLabel(text), r, 0)
            cb = QComboBox()
            cb.addItems(opts)
            cb.setCurrentText(self.cfg.get(k, opts[0]))
            cb.currentTextChanged.connect(lambda v, k=k: self.set_cfg(k, v))
            g.addWidget(cb, r, 1)
        cl.addLayout(g)
        cl.addWidget(QLabel("Neutral: both cancel out. Last: the newest press wins. Up: up wins (hitbox standard). "
                            "Check what your tournament allows."))
        lay.addWidget(c)
        c, cl = card("Game setup")
        cl.addWidget(QLabel("The game sees an Xbox 360 controller. In Fightcade / FBNeo map it once: D-pad = stick, "
                            "X = LP, Y = MP, RB = HP, A = LK, B = MK, RT = HK, Start = Start, Back = Coin. Mapped keys "
                            "are hidden from other programs while the fixer is on."))
        lay.addWidget(c)
        lay.addStretch()

        for l in inner.findChildren(QLabel):
            l.setWordWrap(True)
        sa.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.fill_table()
        self.bridge.changed.connect(self.refresh)
        self.timer = QTimer(self, timeout=self.refresh, interval=50)
        self.timer.start()
        self.fx.start()
        self.refresh()

    # ---------- config ----------
    def save(self):
        os.makedirs(os.path.dirname(CFG), exist_ok=True)
        with open(CFG, "w", encoding="utf-8") as f:
            json.dump(self.cfg, f, indent=2)
        self.fx.reconfigure(self.cfg)

    def set_cfg(self, k, v):
        self.cfg[k] = v
        self.save()

    def set_tournament(self, on):
        self.cfg["tournament"] = on
        self.save()
        self.fill_table()

    def default_layout(self):
        self.cfg["layout"] = {str(k): v for k, v in DEFAULT_LAYOUT.items()}
        self.save()
        self.fill_table()

    @staticmethod
    def describe(a):
        if isinstance(a, dict):
            return f"Kara: {a['kara'][0]}, then {a['kara'][1]} after {a.get('frames', 1)} frame(s)"
        return a

    def fill_table(self):
        items = sorted(self.cfg["layout"].items(), key=lambda kv: (str(kv[1]), int(kv[0])))
        self.table.setRowCount(len(items))
        for r, (vk, a) in enumerate(items):
            self.table.setItem(r, 0, QTableWidgetItem(name(int(vk))))
            text = self.describe(a)
            if is_macro(a):
                text += "  [macro: off in tournament mode]" if self.cfg.get("tournament") else "  [macro]"
            self.table.setItem(r, 1, QTableWidgetItem(text))
            b = QPushButton("Change")
            b.clicked.connect(lambda _=False, vk=vk: self.change(int(vk)))
            self.table.setCellWidget(r, 2, b)

    def start_listen(self, _):
        self.listen = True
        self.status.setText("Press the key to add…")

    def change(self, vk):
        from PySide6.QtWidgets import QInputDialog
        choice, ok = QInputDialog.getItem(self, f"Key {name(vk)}", "This key does:", ACTIONS, 0, False)
        if not ok:
            return
        lay = self.cfg["layout"]
        if choice == "(remove)":
            lay.pop(str(vk), None)
        elif choice.startswith("Kara"):
            plain = list(BUTTONS[:6]) + ["LP+LK", "MP+MK", "HP+HK", "LP+MP+HP", "LK+MK+HK"]
            first, ok1 = QInputDialog.getItem(self, "Kara", "First press:", plain, 4, False)
            then, ok2 = QInputDialog.getItem(self, "Kara", "Then add:", plain, 6, False)
            frames, ok3 = QInputDialog.getInt(self, "Kara", "Frames between them:", 1, 1, 10)
            if not (ok1 and ok2 and ok3):
                return
            lay[str(vk)] = {"kara": [first, then], "frames": frames}
        else:
            lay[str(vk)] = choice.split(" ")[0]
        self.save()
        self.fill_table()

    # ---------- live ----------
    def flip(self):
        self.fx.enabled = not self.fx.enabled
        with self.fx.lock:
            self.fx.send(self.fx.now())

    def roll_reset(self):
        self.fx.stick.most = 0
        self.fx.raw_most = 0

    def refresh(self):
        fx = self.fx
        if self.listen:
            new = [k for k in fx.raw if k != 0x77]
            if new:
                self.listen = None
                vk = new[0]
                self.cfg["layout"].setdefault(str(vk), "LP")
                self.save()
                self.fill_table()
                self.change(vk)
            return
        on = fx.enabled
        self.status.setText("ON: keyboard → virtual controller" if on else "OFF: keys go to programs as normal")
        self.status.setStyleSheet(f"font-size:12pt; font-weight:700; color:{OK if on else WARN};")
        self.toggle.setText("Turn off (F8)" if on else "Turn on (F8)")
        x, y, btn = fx.out
        arrow = {(0, 0): "·", (-1, 0): "←", (1, 0): "→", (0, 1): "↑", (0, -1): "↓",
                 (-1, 1): "↖", (1, 1): "↗", (-1, -1): "↙", (1, -1): "↘"}[(x, y)]
        self.live.setText(f"Stick {arrow}    Buttons: {' '.join(b for b in BUTTONS if b in btn) or '-'}")
        held = sorted(fx.raw)
        fx.raw_most = max(getattr(fx, "raw_most", 0), len(held))
        self.roll.setText(f"Held now ({len(held)}): {', '.join(name(k) for k in held) or '-'}\n"
                          f"Most at once: {fx.raw_most}")

    def closeEvent(self, e):
        self.fx.stop()
        super().closeEvent(e)


def main():
    app = QApplication(sys.argv)
    app.setStyleSheet(QSS)
    try:
        w = Main()
    except Exception as e:  # noqa: BLE001  ViGEmBus missing, vgamepad missing
        QMessageBox.critical(None, "Keyboard Hitbox Fixer", f"Could not start: {e}\n\nInstall ViGEmBus and "
                             "`pip install vgamepad PySide6-Essentials`.")
        return
    w.show()
    sys.exit(app.exec())
