# Keyboard Hitbox Fixer: project context

_Last updated 2026-12-18._

## What this is
A Windows app that turns a normal keyboard into a hitbox-style controller for 2D fighting games. The first target is Street Fighter III: 3rd Strike in Fightcade / FBNeo.

A low-level keyboard hook reads the mapped keys and hides them from other programs. The app sends the result as a virtual Xbox 360 pad through ViGEm (`vgamepad`). In Fightcade, map the pad once: LP=X, MP=Y, HP=RB, LK=A, MK=B, HK=RT, Start, Coin=Back.

It follows the same pattern as Melee Tuner (`../melee-controller-fixxer`): pure logic without Windows or Qt, a thin Windows layer, a PySide6 window.

## How it is built
- **Core** (`kbfix/core.py`): `Stick` takes key events with a time stamp and returns `(x, y, buttons)`. No Windows or Qt code.
- **Windows layer** (`kbfix/winio.py`): a `Pad` per player, a timer thread (kara second press, 1 ms timer plus a short spin). F8 turns it on and off. Two input modes:
  - **One keyboard** (`HookFixer`): low-level hook, P1 only, no driver. Mapped keys are taken from every keyboard.
  - **Separate keyboards** (`intercept.MultiFixer`): the Interception driver tells keyboards apart. P1 and P2 each get a keyboard and a virtual pad; every other keyboard types as normal. Keyboards are saved by slot and hardware id (`core.match_devices`).
- **Release**: `.github/workflows/release.yml` builds a PyInstaller folder on a `v*` tag and attaches a zip to GitHub Releases (with `interception.dll` from the official Interception release). When frozen, `ROOT` is the exe folder and the exe runs its own watchdog (`--watchdog pid`). Notes come from `CHANGELOG.md`.
- **Launch**: `bin/KeyboardHitboxFixer.exe` (a renamed `pythonw` copy, built by `tools/build_exe.py`), Desktop and Start Menu shortcuts from `tools/make_shortcut.ps1`. One instance only.
- **GUI** (`kbfix/gui.py`): layout table with press-to-remap, SOCD choice, key tester, rollover meter. Config in `data/config.json`.
- **Input pipeline**, in order: hook → mapped key? → `Stick.key` → SOCD → buttons, combo keys, kara keys → pad.

## Features
### Present
- Hitbox layout on the keyboard (WASD-style directions, Space = up).
- SOCD cleaning: left+right neutral or last-wins; up+down up-wins, neutral or last-wins.
- Combo keys: one key presses several buttons (for example LP+LK throw). **Macro.**
- Kara keys: press one button, then add others n frames later (for example MK then LP+LK = kara throw). **Macro.**
- Mapped keys are hidden from other programs, so the emulator only sees the pad.
- Tournament mode: one switch turns off every macro (combo and kara keys). The keys stay hidden from the game but send nothing. The layout table marks each macro.
- Two players on one PC: P1 and P2 on their own keyboards, main keyboard untouched (Interception driver).
- Default layout for 3rd Strike, the same for P1 and P2: A S D = left, down, right, Space = up; J K L = LP MP HP; ; = 3P (macro); N M , = LK MK HK; . = 3K (macro); Enter = Start; Backspace = Coin.
- Live view (`kbfix/visual.py`) for P1 and P2, each shown as a hitbox or as the keyboard with its mapped keys.
- Chord check: pick a chord (for example HP+LK+LP), hold it, and see which key the keyboard does not send. One click binds a free key as a combo key for that chord (macro). Custom combo keys of any buttons.
- Panic key Ctrl+Alt+F8: controllers to neutral, every keyboard let go (Interception capture off) until Turn on.
- Watchdog (`kbfix/watchdog.py`, separate-keyboards mode): a second process watches a shared-memory heartbeat from the input loop and ends the app after 1.5 s of silence, so the main keyboard never stays stuck. Logged in `data/logs/watchdog.log`.
- Input history per player (`core.history_rows`, `visual.HistoryView`): frames held, direction, buttons, newest on top.
- Overlay (`visual.Overlay`): frameless always-on-top window with each player's hitbox and history; drag to move, opacity choice, position saved. Not shown over exclusive fullscreen.
- Latency card: key-to-pad time inside the app (median, worst), keyboard report rate estimate (`core.poll_estimate`), last inputs with their CPS3 frame and frame gap.
- Auto map lists the controllers by name, in FBNeo's order (`kbfix/padlist.py`, DirectInput).
- Auto map (`kbfix/fbneo.py`): writes the virtual pads into Fightcade's `emulator/fbneo/config/games/sfiii3nr1.ini`, so no F5 remapping. Backs up the old mapping once; Restore puts it back (for example P2 back to a real pad). FBNeo must be closed, because it saves its mapping on exit.
- A player's keyboard that is unplugged and plugged back in drives that player again.
- The virtual pad sends the left stick and the D-pad together.
- Exe with its own icon, Desktop shortcut, single instance.
- Key tester and a "most keys held at once" meter for checking rollover.
- Game choice (`core.GAMES`): 3rd Strike (Fightcade) or Street Fighter V, each with its own default layout and setup text. SFV: `;` = MP+MK (V-Skill), `.` = HP+HK (V-Trigger), both macros; SFV's default Xbox buttons equal the app's.
- Controller type per app (`pad_type`): Xbox 360 or DualShock 4 (`vgamepad.VDS4Gamepad`; Square=LP, Triangle=MP, R1=HP, Cross=LK, Circle=MK, R2=HK, Options=Start, Share=Coin). Changing it remakes the pads.
- Live card shows each pad's controller slot (`Pad.slot`, ViGEm user index) and warns when a player has no keyboard in the separate-keyboards mode or the app is off.

### Planned (picked by the user, 2026-12-18)
- **Display**: local page for OBS.
- **Practice**: motion trainer (DP, half circle, 360) for keyboards and real controllers; kara throw timing test without the macro.
- **Profiles**: profile per game; hotkey to switch profile; share a layout as a file or code.
- **App**: tray icon; start with Windows; run Auto map by itself before 3rd Strike starts.
- **Devices**: rollover wizard; real controllers pass through the app (same SOCD, practice and view); SOCD per player.
- **Safety**: diagnostic log.
- **Fightcade**: show when 3rd Strike is running; warn when the controller order changed since the last Auto map; swap P1 and P2 keyboards.
- Profiles per game also need the frame rate per game.

## Facts and limits
- FBNeo joystick input codes: `0x4000 | joystick << 8 | code`; 0x00-0x03 stick left/right/up/down, 0x04 RT, 0x05 LT, 0x80+n button n+1 (A B X Y LB RB Back Start). Checked against the user's own hand-made Xbox pad mapping in sfiii3nr1.ini.
- CPS3 runs at about 59.6 Hz, so one frame is about 16.8 ms (`FRAME_MS`).
- Software cannot recover keys the keyboard never reports (rollover limits or ghosting). The fix is a different layout or a combo key, not code.
- Combo keys and kara keys are macros. Most tournaments and online lobbies do not allow them. Say so in the UI.
- Starting the fixer adds a virtual pad, which can shift XInput slots used by other apps (for example Melee Tuner).

## Data (not in git)
- `bin/`: built exe and `interception.dll`.
- `data/config.json`: layout and SOCD settings.

## User's setup and decisions
- Keyboards: one main keyboard for typing, two more keyboards as P1 and P2 controllers (Interception driver installed 2026-12-18, `bin/interception.dll` x64).
- Keyboards are membrane type: keys next to each other on the same matrix line cannot be pressed together (for example HP+LK+LP). This is hardware: use combo keys or another layout, not code.
- 2026-12-21: also plays Street Fighter V (Steam) with the keyboards.
- Fightcade is in `C:\Users\13\Documents\Fightcade`; 3rd Strike config `emulator\fbneo\config\games\sfiii3nr1.ini`. The user's hand-made P2 mapping used an Xbox-style pad on controller 1.
- Default view: P1 as keyboard, P2 as hitbox.
- The user picked the whole feature list under "Planned"; build it in parts.

## Change log
Newest last. Add a line for every change (date, commit, what and why), so work can continue after the conversation is compacted.
- 2026-12-18 `cce9302` First version: hook, SOCD, combo and kara keys, virtual pad, window.
- 2026-12-18 `3e48ccf` CONTEXT.md and `is_macro`.
- 2026-12-18 `a3c6019` Tournament mode: macros send nothing.
- 2026-12-18 `62447b9` P1/P2 on separate keyboards (Interception), exe and Desktop shortcut, 3rd Strike defaults.
- 2026-12-18 `4e218c2` Dialogs had light text on white: dark dialog background.
- 2026-12-18 `d88ea0b` Default layout from the user's FBNeo keys, Fightcade Auto map with backup/restore, keyboard replug.
- 2026-12-18 `0981406` Live view per player (hitbox or keyboard), 3P on `;` and 3K on `.`, controller names in Auto map.
- 2026-12-18 `abe63c3` Chord check with one-click combo key (for keys the keyboard drops), custom combos, latency card.
- 2026-12-18 `f76b60a` Panic key Ctrl+Alt+F8, watchdog process (ends the app if the input loop stalls 1.5 s).
- 2026-12-18 `e570009` Input history per player and the always-on-top overlay. Change log started.
- 2026-12-18 `690cd78` Public repo: README with screenshots and technical notes, CHANGELOG.md, GitHub Actions release build, frozen-exe paths and watchdog. Claude co-author lines removed from history at the user's request.
- 2026-12-18 `a177edb` MIT license (LICENSE in the release zip). Fix: "Show P2 as ..." changed P1's history instead of the P2 view (views and histories were one list).
- 2026-12-18 `378866a` `run.bat`: installs missing packages, checks ViGEmBus, starts the app. Release build skips the vgamepad ViGEmBus installer (it hung CI).
- 2026-12-21 `fd4077e` Street Fighter V support: game choice with SFV layout and setup text, controller slot per pad, warning for a player without a keyboard. Why: in SFV the pads seemed undetected; the user's config had no keyboard for P1.
- 2026-12-21 `ea2059b` DualShock 4 controller type. Why: SFV did not see the virtual Xbox 360 pads (joy.cpl and other games did); SFV reads DS4 natively.
- 2026-12-21 (this commit) Fix: each fixer restart left its watchdog process running (the new heartbeat overwrote the stop mark); stop() now ends it. Found: ScpToolkit (SCP DSx Service) takes over Sony devices, so virtual DS4 pads show as Scp Xbox pads.
