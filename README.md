# CopyNotes

Saves all the text you copy, so you don't need Notepad as a stopover.

Double-click `Start CopyNotes.bat`, then copy as normal. It needs Python 3.10+ on
Windows and nothing else. Copies are saved while the window is open or minimised;
closing it stops saving.

## Start with Windows

Run `./Install-Shortcuts.ps1` from PowerShell in this folder to create two
shortcuts for the current Windows user. The Startup shortcut runs CopyNotes
with `--minimised` at sign-in. The desktop shortcut opens the main window
or restores the running instance. Both use pythonw without a console.

To stop automatic launch, press Win+R, enter `shell:startup` and remove the
CopyNotes shortcut. Closing the app stops capture until the next launch.
Clipboard history stays in the local data folder and is excluded from Git.

## Floating clipboard menu

While CopyNotes is open or minimised, press **Ctrl+Shift+V** in the destination
app. Type to search across your full history, including pinned clips. Use the
arrow keys and Enter, or click a result. Esc dismisses the menu without copying.
The format button changes only this paste. Your choice replaces the current
clipboard contents. If the destination blocks simulated input, press Ctrl+V
yourself. The menu uses the standard Windows paste shortcut.

The status line below the preview shows whether saving is on, paused or
unavailable. It also shows whether Windows registered Ctrl+Shift+V. Retrying
the shortcut leaves paused saving paused.

Uncheck **Ctrl+Shift+V** in the sidebar to restore other apps' use of that shortcut.
CopyNotes remembers this preference. If the shortcut is unavailable, release it
in the other app and check the box again. The menu is unavailable while a modal
CopyNotes dialog is open.

![Quick paste results with search and formatting controls](QuickPaste-preview.png)

## Paste as

- **Plain text** (default): formatting is removed as you copy, so Ctrl+V pastes plain
  text in any app. The original formatting is still saved.
- **With formatting**: copies are left alone, and saved clips paste with their fonts,
  bold, links and so on.

Switching also converts the last formatted clip captured or copied in this session if it is still on the clipboard. In plain mode, cells copied from
Excel paste as values without formulas. Use **With formatting** or **Pause saving** there.

## Using it

- Choose **All clips**, **Pinned**, **Today** or **Links**. Search works within that view.
  Links include clips beginning with http://, https:// or www.
- Press Ctrl+F, type a search, use the arrow keys and press Enter to copy. Esc clears the search.
- Use **New note** (Ctrl+N) or **Edit copy**, then Ctrl+S to save plain text.
  Changed text becomes a separate note. Identical text reuses the existing entry.
- **Clear unpinned** applies across all views, even during a search.

- Double-click a clip, or press Enter, to copy it again. Delete removes it. Ctrl+F searches.
- **Pin** keeps a clip at the top and safe from **Clear unpinned**.
- **Pause saving** stops the app recording or changing copies.

## Limit clipboard history

**Keep unpinned for** defaults to **Forever**. Choose 1, 7 or 30 days and
confirm to permanently remove older unpinned clips across all views, including
notes you wrote. CopyNotes checks the time since each clip was last saved
when you confirm, at startup and on each save. No cleanup runs while idle.

Pin anything you want to keep. Unpinning restores the original age, so the
next check may remove the clip. Expiry updates the database and the text
export. If the export fails, a warning stays visible because the file may
still contain deleted clips. Close any app locking it and choose **Retry now**, or
wait for automatic retries (every 3 to 60 seconds while CopyNotes is running).
The next launch also rebuilds the file. Expiry does not clear the Windows clipboard.

## Your files

Everything stays on this computer, in the `data` folder:

- `notes.txt`: all clips as plain text, pinned first, then newest. The app rewrites it
  about 3 seconds after a change, so edits made there are lost.
- `clips.db`: the clips with their formatting.

These files are not encrypted. Copies that a password manager marks as private are
skipped, but a password copied from an ordinary page is saved, so pause first or delete it.
Images and copied files are not saved.

## Resource use

CopyNotes has no repeating timers. It sleeps until Windows reports a copy or the
shortcut, so it uses about 0% CPU when idle. Keep it minimised for the lowest use:
copies are still saved, but nothing is drawn until you open the window.

## Roadmap

- **Refresh the [earlier main window preview](CopyNotes-preview.png)** with sample clips and the current shortcut checkbox. Keep real clipboard data out of screenshots.

Scores and remaining work are in the [readiness review](docs/READINESS_REVIEW.md).

## Tests

    python -m unittest
