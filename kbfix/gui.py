"""Window: keyboards (P1/P2), layout editor (press a key to bind), SOCD, live view and rollover tester."""
import json
import os
import sys

from PySide6.QtCore import QObject, QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QIcon, QPainter, QPixmap
from PySide6.QtWidgets import (QApplication, QCheckBox, QComboBox, QFrame, QGridLayout, QHBoxLayout, QHeaderView,
                               QLabel, QMainWindow, QMessageBox, QPushButton, QScrollArea, QTableWidget,
                               QTableWidgetItem, QVBoxLayout, QWidget)

from . import fbneo, padlist
from .visual import STYLES, PlayerView
from .core import BUTTONS, DEFAULT_LAYOUT, DIRS, is_macro
from .keynames import name

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CFG = os.path.join(ROOT, "data", "config.json")
BG, CARD, LINE, FG, DIM, ACCENT, OK, WARN = ("#0f1117", "#1e2230", "#2a3042", "#e8eaf0", "#8a90a2",
                                             "#7c6cff", "#46c37b", "#ff5a60")
QSS = f"""* {{ font-family: 'Segoe UI'; font-size: 10pt; color: {FG}; }}
QMainWindow, QWidget#root, QScrollArea, QScrollArea > QWidget > QWidget {{ background: {BG}; }}
QDialog, QMessageBox, QInputDialog {{ background: {CARD}; }}
QListView, QLineEdit {{ background: {BG}; border: 1px solid {LINE}; }}
QFrame#card {{ background: {CARD}; border: 1px solid {LINE}; border-radius: 10px; }}
QFrame#card QLabel {{ background: transparent; }}
QPushButton {{ background: {LINE}; border: none; border-radius: 7px; padding: 6px 12px; font-weight: 600; }}
QPushButton:hover {{ background: #3a4258; }}
QPushButton#primary {{ background: {ACCENT}; color: white; }}
QComboBox, QSpinBox {{ background: {BG}; border: 1px solid {LINE}; border-radius: 6px; padding: 4px 8px; }}
QTableWidget {{ background: {BG}; border: none; gridline-color: {LINE}; }}
QHeaderView::section {{ background: {CARD}; color: {DIM}; border: none; padding: 4px; }}
QLabel#h {{ color: {ACCENT}; font-weight: 700; font-size: 9pt; }}"""

ACTIONS = list(DIRS) + list(BUTTONS) + ["LP+LK (throw)", "MP+MK", "HP+HK (taunt)", "LP+MP+HP (3P)",
                                        "LK+MK+HK (3K)", "Kara: button, then button", "(remove)"]
MODES = [("hook", "One keyboard (no driver)"), ("multi", "Separate keyboards: P1 + P2 (Interception driver)")]
PLAYER_KEYS = ("layout", "p2_layout")
DRIVER_HELP = ("Separate keyboards need the free Interception driver:\n"
               "1. Download Interception from github.com/oblitum/Interception (Releases).\n"
               "2. Run 'command line installer\\install-interception.exe /install' as administrator, "
               "then restart Windows.\n"
               "3. Copy 'library\\x64\\interception.dll' into this app's bin folder.")


def default_cfg():
    lay = {str(k): v for k, v in DEFAULT_LAYOUT.items()}
    return {"mode": "hook", "layout": lay, "p2_layout": dict(lay), "players": [None, None],
            "socd_x": "neutral", "socd_y": "up", "tournament": False}


def load_cfg():
    cfg = default_cfg()
    try:
        with open(CFG, encoding="utf-8") as f:
            cfg.update(json.load(f))
    except (OSError, ValueError):
        pass
    return cfg


def card(title):
    f = QFrame(objectName="card")
    lay = QVBoxLayout(f)
    lay.setContentsMargins(14, 10, 14, 12)
    lay.addWidget(QLabel(title.upper(), objectName="h"))
    return f, lay


def app_pixmap(size):
    """The app icon: a hitbox button layout, drawn here."""
    pm = QPixmap(size, size)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    s = size / 64
    p.setPen(Qt.NoPen)
    p.setBrush(QColor(CARD))
    p.drawRoundedRect(QRectF(2 * s, 8 * s, 60 * s, 48 * s), 10 * s, 10 * s)
    dots = [(12, 26, DIM), (21, 24, DIM), (30, 26, DIM), (25, 44, ACCENT),
            (40, 20, FG), (49, 18, FG), (58, 20, FG), (40, 33, ACCENT), (49, 31, ACCENT), (58, 33, ACCENT)]
    for x, y, c in dots:
        p.setBrush(QColor(c))
        r = 5.2 * s if x > 35 else 4.6 * s
        p.drawEllipse(QPointF(x * s - (2 * s if x > 35 else 0), y * s), r, r)
    p.end()
    return pm


class Bridge(QObject):
    changed = Signal()


class Main(QMainWindow):
    def __init__(self, fixer_cls=None):
        super().__init__()
        self.setWindowTitle("Keyboard Hitbox Fixer")
        self.setWindowIcon(QIcon(app_pixmap(64)))
        self.resize(1000, 800)
        self.cfg = load_cfg()
        self.bridge = Bridge()
        self.listen = None
        self.fixer_cls = fixer_cls
        self.fx = None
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
        self.toggle.clicked.connect(lambda: self.fx.toggle())
        top.addWidget(self.toggle)
        v.addLayout(top)
        sa = QScrollArea(widgetResizable=True)
        inner = QWidget()
        sa.setWidget(inner)
        v.addWidget(sa, 1)
        lay = QVBoxLayout(inner)

        # ---- keyboards ----
        c, cl = card("Keyboards")
        row = QHBoxLayout()
        row.addWidget(QLabel("Mode:"))
        self.mode = QComboBox()
        for _, text in MODES:
            self.mode.addItem(text)
        self.mode.setCurrentIndex([m for m, _ in MODES].index(self.cfg.get("mode", "hook")))
        self.mode.currentIndexChanged.connect(self.set_mode)
        row.addWidget(self.mode, 1)
        cl.addLayout(row)
        self.mode_note = QLabel()
        cl.addWidget(self.mode_note)
        self.kb_rows = QWidget()
        g = QGridLayout(self.kb_rows)
        g.setContentsMargins(0, 4, 0, 0)
        self.kb_label, self.kb_assign = [], []
        for i in range(2):
            g.addWidget(QLabel(f"<b>P{i + 1}</b>"), i, 0)
            lb = QLabel()
            g.addWidget(lb, i, 1)
            b = QPushButton("Choose keyboard…", objectName="primary")
            b.clicked.connect(lambda _=False, i=i: self.start_assign(i))
            g.addWidget(b, i, 2)
            x = QPushButton("Clear")
            x.clicked.connect(lambda _=False, i=i: self.clear_assign(i))
            g.addWidget(x, i, 3)
            g.setColumnStretch(1, 1)
            self.kb_label.append(lb)
            self.kb_assign.append(b)
        cl.addWidget(self.kb_rows)
        lay.addWidget(c)

        c, cl = card("Live")
        views = QHBoxLayout()
        self.views = []
        for i in range(2):
            col = QVBoxLayout()
            pv = PlayerView(f"P{i + 1}", lambda i=i: self.pad_source(i),
                            self.cfg.get("view_styles", ["Keyboard", "Hitbox"])[i])
            col.addWidget(pv)
            cb = QComboBox()
            cb.addItems([f"Show P{i + 1} as {s.lower()}" for s in STYLES])
            cb.setCurrentIndex(STYLES.index(pv.style))
            cb.currentIndexChanged.connect(lambda j, i=i: self.set_view(i, j))
            col.addWidget(cb)
            views.addLayout(col)
            self.views.append(pv)
        cl.addLayout(views)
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
        row = QHBoxLayout()
        self.who_label = QLabel("Edit layout for:")
        row.addWidget(self.who_label)
        self.who = QComboBox()
        self.who.addItems(["P1", "P2"])
        self.who.currentIndexChanged.connect(lambda _: self.fill_table())
        row.addWidget(self.who)
        copy = QPushButton("Copy to the other player")
        copy.clicked.connect(self.copy_layout)
        self.copy_btn = copy
        row.addWidget(copy)
        row.addStretch()
        cl.addLayout(row)
        self.table = QTableWidget(0, 3)
        self.table.setHorizontalHeaderLabels(["Key", "Does", ""])
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.table.verticalHeader().hide()
        self.table.setMinimumHeight(360)
        cl.addWidget(self.table)
        row = QHBoxLayout()
        add = QPushButton("Add a key…", objectName="primary")
        add.clicked.connect(self.start_listen)
        row.addWidget(add)
        dflt = QPushButton("Default 3rd Strike layout")
        dflt.clicked.connect(self.default_layout)
        row.addWidget(dflt)
        row.addStretch()
        cl.addLayout(row)
        lay.addWidget(c)

        c, cl = card("SOCD (opposite directions together)")
        g = QGridLayout()
        for r, (k, text, opts) in enumerate((("socd_x", "Left + right", ["neutral", "last"]),
                                             ("socd_y", "Up + down", ["up", "neutral", "last"]))):
            g.addWidget(QLabel(text), r, 0)
            cb = QComboBox()
            cb.addItems(opts)
            cb.setCurrentText(self.cfg.get(k, opts[0]))
            cb.currentTextChanged.connect(lambda val, k=k: self.set_cfg(k, val))
            g.addWidget(cb, r, 1)
        cl.addLayout(g)
        cl.addWidget(QLabel("Neutral: both cancel out. Last: the newest press wins. Up: up wins (hitbox standard). "
                            "Check what your tournament allows."))
        lay.addWidget(c)

        c, cl = card("Game setup: 3rd Strike in Fightcade")
        cl.addWidget(QLabel(
            "Each player is an Xbox 360 controller. P1 is made first, so it is the first controller.\n"
            "Use 'Auto map' below, or in 3rd Strike press F5 and map each player by hand: "
            "D-pad or stick = directions, X = LP, Y = MP, RB = HP, A = LK, B = MK, RT = HK, Start = Start, "
            "Back = Coin.\n"
            "Default keys (P1 and P2): A S D = left, down, right, Space = up; J K L = LP MP HP; "
            "; = LP+MP+HP (3P, combo key, macro); N M , = LK MK HK; . = LK+MK+HK (3K, combo key, macro); "
            "Enter = Start; Backspace = Coin.\n"
            "Other virtual pads (for example Melee Tuner) take controller slots too: close them first so "
            "P1 and P2 keep their numbers."))
        lay.addWidget(c)

        c, cl = card("Auto map Fightcade (3rd Strike)")
        cl.addWidget(QLabel(
            "Writes the controllers into FBNeo's 3rd Strike config, so no remapping in F5. Close 3rd Strike first: "
            "FBNeo saves its own mapping when it closes. The first time, the old mapping is backed up, and "
            "'Restore' puts it back (for example to give P2 back to a real controller).\n"
            "Controller number: 0 is the first controller Windows lists. With only this app's pads plugged in, "
            "P1 = 0 and P2 = 1."))
        g = QGridLayout()
        self.joy = []
        for i in range(2):
            g.addWidget(QLabel(f"P{i + 1}"), i, 0)
            cb = QComboBox()
            cb.addItems(["Leave as it is"] + [f"Controller {n}" for n in range(4)])
            cb.setCurrentIndex(self.cfg.get("fc_joys", [1, 2])[i])
            cb.currentIndexChanged.connect(self.set_joys)
            g.addWidget(cb, i, 1)
            self.joy.append(cb)
        g.setColumnStretch(2, 1)
        cl.addLayout(g)
        self.pads_note = QLabel()
        self.pads_note.setTextFormat(Qt.RichText)
        cl.addWidget(self.pads_note)
        row = QHBoxLayout()
        b = QPushButton("Refresh controller list")
        b.clicked.connect(self.list_pads)
        row.addWidget(b)
        b = QPushButton("Auto map", objectName="primary")
        b.clicked.connect(self.auto_map)
        row.addWidget(b)
        b = QPushButton("Restore")
        b.clicked.connect(self.restore_map)
        row.addWidget(b)
        row.addStretch()
        cl.addLayout(row)
        self.map_note = QLabel()
        cl.addWidget(self.map_note)
        self.list_pads()
        lay.addWidget(c)
        lay.addStretch()

        for lbl in inner.findChildren(QLabel):
            lbl.setWordWrap(True)
        sa.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.bridge.changed.connect(self.refresh)
        self.timer = QTimer(self, timeout=self.refresh, interval=50)
        self.start_fixer()
        self.timer.start()

    # ---------- fixer ----------
    def start_fixer(self):
        """(Re)start the fixer for the current mode. Falls back to one keyboard if the driver is missing."""
        if self.fx:
            self.fx.stop()
            self.fx = None
        if self.fixer_cls:
            self.fx = self.fixer_cls(self.cfg, self.bridge.changed.emit)
        else:
            from .winio import HookFixer, make_fixer
            try:
                self.fx = make_fixer(self.cfg, self.bridge.changed.emit)
            except (RuntimeError, OSError) as e:
                QMessageBox.warning(self, "Keyboard Hitbox Fixer", f"{e}\n\n{DRIVER_HELP}\n\n"
                                    "Using one keyboard for now.")
                self.cfg["mode"] = "hook"
                self.mode.blockSignals(True)
                self.mode.setCurrentIndex(0)
                self.mode.blockSignals(False)
                self.fx = HookFixer(self.cfg, self.bridge.changed.emit)
        self.fx.start()
        self.show_mode()
        self.fill_table()
        self.refresh()

    def multi(self):
        return self.cfg.get("mode") == "multi" and len(self.fx.pads) > 1

    def show_mode(self):
        multi = self.multi()
        self.kb_rows.setVisible(multi)
        for w in (self.who_label, self.who, self.copy_btn):
            w.setVisible(multi)
        if not multi:
            self.who.setCurrentIndex(0)
        self.mode_note.setText(
            "Each player has a keyboard of their own. Those keyboards only drive their controller; every other "
            "keyboard types as normal. Click 'Choose keyboard…', then press any key on that keyboard."
            if multi else
            "One keyboard drives P1. Mapped keys are taken from every keyboard while the fixer is on, so you "
            "cannot type them (press F8 to type). For two keyboards, choose the separate-keyboards mode.")

    # ---------- config ----------
    def save(self):
        os.makedirs(os.path.dirname(CFG), exist_ok=True)
        with open(CFG, "w", encoding="utf-8") as f:
            json.dump(self.cfg, f, indent=2)
        self.fx.reconfigure(self.cfg)

    def set_cfg(self, k, val):
        self.cfg[k] = val
        self.save()

    def set_mode(self, i):
        self.cfg["mode"] = MODES[i][0]
        self.save()
        self.start_fixer()

    def set_tournament(self, on):
        self.cfg["tournament"] = on
        self.save()
        self.fill_table()

    def lay_key(self):
        return PLAYER_KEYS[self.who.currentIndex()]

    def layout(self):
        return self.cfg.setdefault(self.lay_key(), dict(self.cfg["layout"]))

    def default_layout(self):
        self.cfg[self.lay_key()] = {str(k): val for k, val in DEFAULT_LAYOUT.items()}
        self.save()
        self.fill_table()

    def copy_layout(self):
        i = self.who.currentIndex()
        self.cfg[PLAYER_KEYS[1 - i]] = json.loads(json.dumps(self.layout()))
        self.save()

    # ---------- live view ----------
    def pad_source(self, i):
        fx = self.fx
        if fx is None or i >= len(fx.pads):
            return None, None
        return fx.pads[i], fx

    def set_view(self, i, j):
        styles = list(self.cfg.get("view_styles", ["Keyboard", "Hitbox"]))
        styles[i] = STYLES[j]
        self.cfg["view_styles"] = styles
        self.views[i].set_style(STYLES[j])
        self.save()

    # ---------- Fightcade ----------
    def list_pads(self):
        """Names of the controllers, numbered the way FBNeo numbers them."""
        names = padlist.controllers()
        for cb in self.joy:
            for n in range(4):
                label = f"Controller {n}" + (f": {names[n]}" if n < len(names) else " (not plugged in)")
                cb.setItemText(n + 1, label)
        if names:
            rows = "".join(f"<br>&nbsp;&nbsp;{n}: {name}" for n, name in enumerate(names))
            self.pads_note.setText(f"Controllers now (FBNeo order):{rows}<br><span style='color:{DIM}'>"
                                   "This app's pads are named 'Controller (XBOX 360 For Windows)'.</span>")
        else:
            self.pads_note.setText("No controller found. Turn the fixer on, then press Refresh.")

    def set_joys(self, _=None):
        self.cfg["fc_joys"] = [cb.currentIndex() for cb in self.joy]
        self.save()

    @staticmethod
    def fbneo_running():
        import subprocess
        out = subprocess.run(["tasklist", "/FI", "IMAGENAME eq fcadefbneo.exe", "/NH"], capture_output=True,
                             text=True, creationflags=0x08000000).stdout
        return "fcadefbneo.exe" in out.lower()

    def auto_map(self):
        if self.fbneo_running():
            self.map_note.setText(f"<span style='color:{WARN}'>Close 3rd Strike (FBNeo) first, then try again."
                                  "</span>")
            return
        joys = {i + 1: (cb.currentIndex() - 1 if cb.currentIndex() else None) for i, cb in enumerate(self.joy)}
        try:
            path = fbneo.apply(joys, self.cfg.get("fc_dir", fbneo.DEFAULT_DIR))
        except OSError as e:
            self.map_note.setText(f"<span style='color:{WARN}'>Could not write the config: {e}. Open 3rd Strike "
                                  "in Fightcade once, so FBNeo makes it.</span>")
            return
        self.map_note.setText(f"<span style='color:{OK}'>Done: {path}</span>")

    def restore_map(self):
        if self.fbneo_running():
            self.map_note.setText(f"<span style='color:{WARN}'>Close 3rd Strike (FBNeo) first.</span>")
            return
        ok = fbneo.restore(self.cfg.get("fc_dir", fbneo.DEFAULT_DIR))
        self.map_note.setText(f"<span style='color:{OK}'>Old mapping is back.</span>" if ok else
                              "No backup yet: Auto map has not been used.")

    # ---------- keyboards ----------
    def start_assign(self, i):
        self.fx.assigning = i
        self.refresh()

    def clear_assign(self, i):
        self.fx.assigning = None
        self.fx.unassign(i)
        self.save()

    # ---------- layout table ----------
    @staticmethod
    def describe(a):
        if isinstance(a, dict):
            return f"Kara: {a['kara'][0]}, then {a['kara'][1]} after {a.get('frames', 1)} frame(s)"
        return a

    def fill_table(self):
        items = sorted(self.layout().items(), key=lambda kv: (str(kv[1]), int(kv[0])))
        self.table.setRowCount(len(items))
        for r, (vk, a) in enumerate(items):
            text = self.describe(a)
            if is_macro(a):
                text += "  [macro: off in tournament mode]" if self.cfg.get("tournament") else "  [macro]"
            self.table.setItem(r, 0, QTableWidgetItem(name(int(vk))))
            self.table.setItem(r, 1, QTableWidgetItem(text))
            b = QPushButton("Change")
            b.clicked.connect(lambda _=False, vk=vk: self.change(int(vk)))
            self.table.setCellWidget(r, 2, b)

    def start_listen(self):
        self.listen = True
        self.status.setText("Press the key to add…")

    def change(self, vk):
        from PySide6.QtWidgets import QInputDialog
        choice, ok = QInputDialog.getItem(self, f"Key {name(vk)}", "This key does:", ACTIONS, 0, False)
        if not ok:
            return
        lay = self.layout()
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
    def roll_reset(self):
        for p in self.fx.pads:
            p.stick.most = 0
        self.fx.raw_most = 0

    def refresh(self):
        fx = self.fx
        if fx is None:
            return
        if self.listen:
            new = [k for k in fx.raw if k != 0x77]
            if new:
                self.listen = None
                vk = new[0]
                self.layout().setdefault(str(vk), "LP")
                self.save()
                self.fill_table()
                self.change(vk)
            return
        if self.multi():
            if getattr(fx, "last_assigned", None):
                fx.last_assigned = None
                self.cfg["players"] = fx.cfg.get("players")
                self.save()
            for i in range(2):
                dev = fx.devs[i]
                if fx.assigning == i:
                    self.kb_label[i].setText(f"<span style='color:{ACCENT}'>Press any key on P{i + 1}'s "
                                             "keyboard…</span>")
                elif dev:
                    hw = fx.hwids.get(dev, "")
                    self.kb_label[i].setText(f"Keyboard #{dev}  <span style='color:{DIM}'>{hw[:60]}</span>")
                else:
                    self.kb_label[i].setText(f"<span style='color:{WARN}'>No keyboard chosen</span>")
        on = fx.enabled
        self.status.setText("ON: keyboard → virtual controller" if on else "OFF: keys go to programs as normal")
        self.status.setStyleSheet(f"font-size:12pt; font-weight:700; color:{OK if on else WARN};")
        self.toggle.setText("Turn off (F8)" if on else "Turn on (F8)")
        arrows = {(0, 0): "·", (-1, 0): "←", (1, 0): "→", (0, 1): "↑", (0, -1): "↓",
                  (-1, 1): "↖", (1, 1): "↗", (-1, -1): "↙", (1, -1): "↘"}
        lines = []
        for i, p in enumerate(fx.pads):
            x, y, btn = p.out
            lines.append(f"P{i + 1}  Stick {arrows[(x, y)]}    Buttons: "
                         f"{' '.join(b for b in BUTTONS if b in btn) or '-'}")
        self.live.setText("\n".join(lines))
        for pv in self.views:
            pv.update()
        held = sorted(fx.raw)
        fx.raw_most = max(fx.raw_most, len(held))
        self.roll.setText(f"Held now ({len(held)}): {', '.join(name(k) for k in held) or '-'}\n"
                          f"Most at once: {fx.raw_most}")

    def closeEvent(self, e):
        if self.fx:
            self.fx.stop()
        super().closeEvent(e)


def main():
    app = QApplication(sys.argv)
    app.setStyleSheet(QSS)
    app.setWindowIcon(QIcon(app_pixmap(64)))
    try:
        w = Main()
    except Exception as e:  # noqa: BLE001  ViGEmBus missing, vgamepad missing
        QMessageBox.critical(None, "Keyboard Hitbox Fixer", f"Could not start: {e}\n\nInstall ViGEmBus and "
                             "`pip install -r requirements.txt`.")
        return
    w.show()
    sys.exit(app.exec())
