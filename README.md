# Rayman Legends fast launch (Steam, Proton, Linux)

Two small changes that make Rayman Legends start in seconds and let Steam see when you quit:

1. **Ubisoft Connect stub.** Ubisoft's servers are gone, but the game still starts Ubisoft
   Connect (`upc.exe` and a web browser) on every launch and waits for it, which adds
   ~20 s. Worse, when you quit, Ubisoft Connect keeps running inside the Proton prefix, so
   Steam believes the game is still running and keeps counting playtime.
   A tiny replacement for `uplay_r1_loader.dll` answers the game's 14 Ubisoft calls locally.
2. **No intro logo.** Replaces the 10 s Ubisoft logo video with a ~0.3 s clip.
   Video from the "No More Intro" mod for Rayman Control Panel (author "UUID", v1.0.0,
   `assets/nointro-metadata.jsonc`). It only replaces
   `video/ubilogo_lums_framework_720p.bik`. The story intro `cine_gameintro.bik` is untouched.

Your save is not touched. Online features that need Ubisoft (friends, achievements, the
original daily challenges) do not work with the stub; they do not work without it either,
because the servers are shut down.

## Install

    python3 -I fastlaunch.py status
    python3 -I fastlaunch.py install

- Needs only Python 3 and no sudo. Close the game first.
- The game's save lives in `.../Documents/Rayman Legends/<Ubisoft account name>/`. The script
  uses that folder name as the stub's username, so the game finds your save. It is found
  automatically when there is exactly one folder; otherwise pass `--name ACCOUNT`.
  With a wrong name the game offers only "new game" (your save is not lost; reinstall with
  the right name).
- Steam **launch options must be empty** (an old `pkill` workaround is not needed).
- `--game DIR` points at a game folder that is not in the default Steam library
  (`~/.local/share/Steam/steamapps/common/Rayman Legends`).
- `--no-stub` or `--no-intro` installs only one of the two changes.
- Safe to run again (for example to change the name).

## What it changes

| File in the game folder | Change | Original kept as |
|---|---|---|
| `uplay_r1_loader.dll` | replaced by a 2 KB stub, built by `fastlaunch.py` | `uplay_r1_loader.dll.real` |
| `video/ubilogo_lums_framework_720p.bik` | replaced by `assets/ubilogo_lums_framework_720p.bik` | `...bik.orig` |

Nothing else is written. Nothing is installed in the Wine prefix or in Steam's config.

## Uninstall

Pick any one:

1. **Script (recommended):** `python3 -I fastlaunch.py uninstall`
   (`--no-stub` / `--no-intro` to undo only one part). Puts the saved originals back.
2. **By hand:** in the game folder, rename `uplay_r1_loader.dll.real` over
   `uplay_r1_loader.dll`, and `video/ubilogo_lums_framework_720p.bik.orig` over
   `video/ubilogo_lums_framework_720p.bik`.
3. **Steam:** right-click the game, Properties, Installed Files, "Verify integrity of game
   files". Steam replaces both files with the originals (leaving the `.real` / `.orig`
   copies behind; delete them).
4. **Reinstall the game** in Steam.

After undoing the stub, Ubisoft Connect starts again and lingers after quitting. Workaround:
a Steam launch option that kills it when the game exits is awkward because Wine waits for
it; the stub is the practical fix.

A game update or "verify files" restores the originals; just run `install` again.

## How the stub works (for the curious)

The game's program imports 14 functions from `uplay_r1_loader.dll` (all `cdecl`):

| Function | Stub answer |
|---|---|
| `UPLAY_Startup` | 0 (the game treats 0 as success) |
| `UPLAY_USER_GetUsername`, `UPLAY_USER_GetPassword` | copies the account name / a fixed word into the buffer |
| `UPLAY_USER_IsConnected` | 1 |
| all others (events, friends, achievements, overlapped operations, update, release) | 0 |

The DLL is a hand-assembled 32-bit PE with a position-independent copy routine, written by
`build_stub()` in `fastlaunch.py`; no compiler is needed. The original game login sends the
name and password to Ubisoft; those servers no longer exist.

## Checked (and not checked)

Verified on one machine (Steam, Proton Experimental): fast launch, existing save loads,
Steam sees the game end. Not verified: the intro replacement on every GPU/Proton version,
and the stub with online services other than the local challenge server this was made for.
The mod video was inspected for a sound Bink header, a size that matches its header and
no executable or script content before use; it was not checked frame by frame.
