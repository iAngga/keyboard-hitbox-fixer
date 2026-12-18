# Keyboard Hitbox Fixer

Use a normal keyboard as a hitbox-style controller for 2D fighting games. First target: **Street Fighter III: 3rd Strike** in **Fightcade / FBNeo**.

The app reads the keys you mapped, hides them from every other program, and sends a clean **virtual Xbox 360 pad** to the game. With a second and third keyboard, P1 and P2 can each play on a keyboard of their own while your main keyboard keeps typing as normal.

![Main window: P1 shown as a keyboard, P2 as a hitbox, input history below](docs/screenshots/main.png)

| Overlay over the game | Chord check, latency and layout |
|---|---|
| ![Overlay](docs/screenshots/overlay.png) | ![Tools](docs/screenshots/tools.png) |

## Features
- **SOCD cleaning**: left+right gives neutral or last-wins; up+down gives up-wins, neutral or last-wins.
- **3rd Strike layout** for P1 and P2, changeable per key:

  | Key | Input | Key | Input |
  |---|---|---|---|
  | `A` `S` `D` | left, down, right | `Space` | up |
  | `J` `K` `L` | LP, MP, HP | `;` | LP+MP+HP (macro) |
  | `N` `M` `,` | LK, MK, HK | `.` | LK+MK+HK (macro) |
  | `Enter` | Start | `Backspace` | Coin |

- **Two players on one PC** (separate-keyboards mode, Interception driver). The main keyboard is never touched. A replugged keyboard returns to its player.
- **Combo keys** (one key, several buttons) and **kara keys** (second button a set number of frames later). **These are macros.** Most tournaments and online lobbies ban them. **Tournament mode** turns all of them off with one switch.
- **Chord check**: hold a chord such as HP+LK+LP and see which key the keyboard does not report. One click binds a free key as a combo key for that chord.
- **Fightcade Auto map**: writes the virtual pads into `sfiii3nr1.ini`, so no F5 remapping. The old mapping is backed up and **Restore** puts it back.
- **Live view** per player as a hitbox or as the keyboard, **input history** in CPS3 frames, **overlay** that stays on top of the game.
- **Latency card**: time from key to pad inside the app, keyboard report rate, frame gaps between inputs.
- **Safety**: `Ctrl+Alt+F8` releases every keyboard at once. A watchdog process ends the app if its input loop stops for 1.5 s, so your main keyboard can never stay stuck.

## Install
1. Install **[ViGEmBus](https://github.com/nefarius/ViGEmBus/releases)** (the virtual pad driver).
2. Download `KeyboardHitboxFixer-windows.zip` from **[Releases](../../releases)**, unzip it anywhere, and run `KeyboardHitboxFixer.exe`.
3. Only for two keyboards as P1 and P2: install the **[Interception](https://github.com/oblitum/Interception/releases)** driver (`install-interception.exe /install` in an admin terminal), then **reboot**. `interception.dll` is already in the zip.

Settings are saved in `data/` next to the exe.

## Use with Fightcade
1. Open the app. It turns on by itself (`F8` turns it off and on).
2. **Separate keyboards**: pick the mode, click **Choose keyboard...** for P1, press a key on that keyboard, then the same for P2.
3. Close Fightcade's emulator, click **Auto map** and pick the controller number of each virtual pad. Or map it once by hand in FBNeo: LP=X, MP=Y, HP=RB, LK=A, MK=B, HK=RT, Start, Coin=Back.
4. Play. Turn on **Tournament mode** when macros are not allowed.

## Technical notes
**Pipeline**

```
keyboard ─► hook (one keyboard)        ─► Stick: SOCD, buttons,  ─► virtual Xbox 360 pad ─► FBNeo
         └► Interception (per keyboard)    combo and kara keys        (ViGEm, vgamepad)
```

- `kbfix/core.py` holds all input logic and has no Windows or Qt code, so it is covered by unit tests. `Stick` takes key events with a time stamp and returns stick and buttons.
- **One-keyboard mode** uses a low-level keyboard hook (`WH_KEYBOARD_LL`) and swallows mapped keys. Windows removes a hook that answers too slowly, so the callback only updates state and sends the pad.
- **Separate-keyboards mode** reads strokes from the Interception driver, which can tell keyboards apart. Strokes from the main keyboard are passed straight back; strokes from P1/P2 keyboards are swallowed. Keyboards are remembered by slot and hardware id.
- **Kara keys** run on a timer thread (1 ms timer plus a short spin) so the second press lands on the right frame. One CPS3 frame is about 16.8 ms (59.6 Hz).
- The pad sends the **D-pad and left stick together**, so any FBNeo mapping works.
- **Auto map** writes FBNeo joystick codes (`0x4000 | joystick << 8 | code`). Controller numbers come from DirectInput in the same order FBNeo uses.
- **Watchdog**: the input loop writes a time stamp into shared memory every pass. A second process ends the app if it stops changing for 1.5 s.

**Limits**
- Software cannot recover a key the keyboard never reports. Many membrane keyboards cannot send some keys together (rollover, ghosting). Use **Chord check** to find them, then a combo key or another layout.
- Starting the app adds a virtual pad, which can shift XInput slot numbers in other apps.
- The overlay shows over windowed or borderless games, not exclusive fullscreen.

## Run from source
Easiest: double-click **`run.bat`**. It checks Python, installs the packages if any are missing, checks that ViGEmBus is installed, then starts the app.

By hand:
Needs Python 3.11+ and ViGEmBus.

```powershell
pip install -r requirements.txt
python -m unittest discover -s tests
pythonw "Keyboard Hitbox Fixer.pyw"
```

`powershell -File tools/make_shortcut.ps1` builds `bin/KeyboardHitboxFixer.exe` (a renamed `pythonw` with the app icon) and adds Desktop and Start Menu shortcuts. For the separate-keyboards mode, put `interception.dll` (x64) in `bin/`.

## Release
Push a tag and GitHub Actions tests, builds and publishes the zip on the Releases page, with the notes from `CHANGELOG.md`:

```powershell
git tag v0.1.1
git push origin v0.1.1
```

| Path | What |
|---|---|
| `kbfix/core.py` | layout, SOCD, combo and kara logic (no Windows code) |
| `kbfix/winio.py` | virtual pad, hook mode, kara timer |
| `kbfix/intercept.py` | separate-keyboards mode (Interception) |
| `kbfix/gui.py`, `kbfix/visual.py` | window, live view, history, overlay |
| `kbfix/fbneo.py`, `kbfix/padlist.py` | Fightcade Auto map, controller names |
| `kbfix/watchdog.py` | watchdog process |
| `tests/` | unit tests |
| `.github/workflows/release.yml` | release build |

## License
MIT, see [LICENSE](LICENSE). The release zip also contains `interception.dll` from [Interception](https://github.com/oblitum/Interception), which has its own license (LGPL 3.0 for non-commercial use, included as `bin/interception-LGPL-3.0.txt`). ViGEmBus is installed separately.
