# CLAUDE.md

Read `CONTEXT.md` first. It lists the features, the plan and the limits.

Keyboard Hitbox Fixer turns a normal keyboard into a hitbox-style controller for 2D fighting games such as Street Fighter III: 3rd Strike, played in Fightcade / FBNeo. A low-level keyboard hook reads the mapped keys and hides them from other programs. The app then sends a virtual Xbox 360 pad through ViGEm (`vgamepad`).

## Commands
- Tests: `python -m unittest discover -s tests`
- Run: the Desktop shortcut "Keyboard Hitbox Fixer", or double-click `Keyboard Hitbox Fixer.pyw` (needs ViGEmBus and `pip install -r requirements.txt`).
- Rebuild the exe and shortcuts after a Python upgrade: `powershell -File tools/make_shortcut.ps1`.

## Rules
- Talk to the user in Indonesian. Code, UI and commit messages are in English. Commit every change.
- **Keep `CONTEXT.md` current in the same commit**: move finished items from Planned to Present, and add a line to its Change log (date, commit, what and why). It is the reference after the conversation is compacted.
- `kbfix/core.py` holds no Windows or Qt code, so all input logic can be unit tested.
- The hook callback (`winio.HookFixer._hook`) and the Interception loop (`intercept.MultiFixer._input_loop`) must stay fast. The main keyboard waits for the Interception loop. Windows drops a low-level hook that runs too long.
- Software cannot recover keys the keyboard does not report (rollover or ghosting). Fix those with layout changes and combo keys, never with promises.
- Kara keys and combo keys act like macros. Say so wherever they appear.
- Do not start the real fixer from tests: it hooks the user's keyboard and adds a virtual pad, which also shifts the XInput slots used by Melee Tuner.

## Files
- `kbfix/core.py`: layout, SOCD, combo and kara logic.
- `kbfix/winio.py`: `Pad`, shared `Fixer` (kara timer, F8 on/off), `HookFixer` (one keyboard, no driver).
- `kbfix/intercept.py`: `MultiFixer`, P1 and P2 on their own keyboards through the Interception driver (`bin/interception.dll`).
- `tools/build_exe.py`, `tools/make_shortcut.ps1`: `bin/KeyboardHitboxFixer.exe` and shortcuts.
- `kbfix/gui.py`: window and config (`data/config.json`).
- `kbfix/visual.py`: live hitbox/keyboard view, input history, overlay.
- `kbfix/fbneo.py`, `kbfix/padlist.py`: Fightcade Auto map and controller names.
- `kbfix/watchdog.py`: watchdog process for the separate-keyboards mode.
- `kbfix/keynames.py`: names for virtual-key codes.
