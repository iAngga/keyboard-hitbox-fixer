# CLAUDE.md

Read `CONTEXT.md` first. It lists the features, the plan and the limits.

Keyboard Hitbox Fixer turns a normal keyboard into a hitbox-style controller for 2D fighting games such as Street Fighter III: 3rd Strike, played in Fightcade / FBNeo. A low-level keyboard hook reads the mapped keys and hides them from other programs. The app then sends a virtual Xbox 360 pad through ViGEm (`vgamepad`).

## Commands
- Tests: `python -m unittest discover -s tests`
- Run: double-click `Keyboard Hitbox Fixer.pyw` (needs ViGEmBus and `pip install -r requirements.txt`).

## Rules
- Talk to the user in Indonesian. Code, UI and commit messages are in English. Commit every change.
- `kbfix/core.py` holds no Windows or Qt code, so all input logic can be unit tested.
- The hook callback (`winio.Fixer._hook`) must stay fast. Windows drops a low-level hook that runs too long.
- Software cannot recover keys the keyboard does not report (rollover or ghosting). Fix those with layout changes and combo keys, never with promises.
- Kara keys and combo keys act like macros. Say so wherever they appear.
- Do not start the real fixer from tests: it hooks the user's keyboard and adds a virtual pad, which also shifts the XInput slots used by Melee Tuner.

## Files
- `kbfix/core.py`: layout, SOCD, combo and kara logic.
- `kbfix/winio.py`: keyboard hook, kara timer, virtual pad. F8 turns it on and off.
- `kbfix/gui.py`: window and config (`data/config.json`).
- `kbfix/keynames.py`: names for virtual-key codes.
