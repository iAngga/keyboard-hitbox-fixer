# Changelog

## Unreleased

### Added
- Controller type: Xbox 360 or DualShock 4. Use DualShock 4 for games that miss the Xbox pad, such as Street Fighter V on some PCs.
- Street Fighter V: pick the game in Game setup; SFV layout with V-Skill (`;`, MP+MK) and V-Trigger (`.`, HP+HK) combo keys (macros) and setup notes.
- Live card shows which controller slot each player's pad has, and warns when a player has no keyboard or the app is off.

## v0.1.1 - 2026-12-18

### Fixed
- Release build no longer hangs: the ViGEmBus installer of `vgamepad` is skipped in CI.
- The P2 view now changes with "Show P2 as hitbox/keyboard" (it changed P1's input history before).

### Added
- MIT license.

## v0.1.0 - 2026-12-18

First public release.

### Added
- Keyboard to virtual Xbox 360 pad (ViGEm) with SOCD cleaning: left+right neutral or last-wins; up+down up-wins, neutral or last-wins.
- Default 3rd Strike layout, the same for P1 and P2: `A S D` left/down/right, `Space` up, `J K L` LP/MP/HP, `N M ,` LK/MK/HK, `;` 3P, `.` 3K, `Enter` Start, `Backspace` Coin.
- Two modes: **one keyboard** (low-level hook, no driver) and **separate keyboards** (Interception driver): P1 and P2 each on a keyboard of their own while the main keyboard keeps typing. An unplugged keyboard goes back to its player when plugged in again.
- Combo keys and kara keys. **Both are macros.** Tournament mode turns every macro off with one switch.
- Chord check: hold a chord and see which key the keyboard drops, then bind a free key as a combo key for it in one click.
- Fightcade Auto map: writes the virtual pads into FBNeo's `sfiii3nr1.ini`, with a backup and Restore. Lists controllers by name in FBNeo's order.
- Live view per player (hitbox or keyboard), input history in CPS3 frames, and an always-on-top overlay.
- Latency and timing card: time inside the app, keyboard report rate, frame gaps.
- Safety: panic key `Ctrl+Alt+F8` lets go of every keyboard; a watchdog process ends the app if the input loop stalls for 1.5 s.
- Windows release build (GitHub Actions) with the Interception library included.
