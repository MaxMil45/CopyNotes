"""Saves clips to clips.db and keeps a plain, Notepad-friendly notes.txt beside it."""
import os
import sqlite3
from datetime import datetime, timedelta
from pathlib import Path

from clipboard import Clip


class Store:
    RETENTION = {0: "Forever", 1: "1 day", 7: "7 days", 30: "30 days"}

    def __init__(self, folder: Path, *, clock=datetime.now):
        self.clock = clock
        folder.mkdir(parents=True, exist_ok=True)
        self.notes_file = folder / "notes.txt"
        self.on_change = None  # set by the app to delay notes.txt updates
        self.db = sqlite3.connect(folder / "clips.db")
        self.db.create_function("matches", 2, lambda needle, text: needle in text.casefold(),
                                deterministic=True)
        self.db.executescript(
            """
            PRAGMA secure_delete = ON;
            CREATE TABLE IF NOT EXISTS clips (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                text TEXT NOT NULL UNIQUE,
                html BLOB, rtf BLOB,
                copied_at TEXT NOT NULL,
                pinned INTEGER NOT NULL DEFAULT 0
            );
            CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT);
            """
        )
        saved = self.get_setting("retention_days", "0")
        self.days = next((d for d in self.RETENTION if str(d) == saved), 0)
        with self.db:
            self._expire(self.days, self.clock())
        self.changed()

    def _expire(self, days, now):
        if not days:
            return 0
        cutoff = (now - timedelta(days=days)).isoformat(timespec="microseconds")
        return self.db.execute(
            "DELETE FROM clips WHERE pinned = 0 AND copied_at <= ?", (cutoff,)
        ).rowcount

    def set_retention(self, days: int) -> int:
        if days not in self.RETENTION:
            raise ValueError("Unknown retention period")
        with self.db:
            self.db.execute("INSERT OR REPLACE INTO settings VALUES ('retention_days', ?)",
                            (str(days),))
            removed = self._expire(days, self.clock())
        self.days = days
        if removed:
            self.changed()
        return removed

    def add(self, clip: Clip) -> int:
        """Save a clip. Copying the same text again moves it back to the top."""
        text = clip.text.encode("utf-8", "replace").decode("utf-8")
        now = self.clock()
        with self.db:
            self._expire(self.days, now)
            row = self.db.execute(
                """
                INSERT INTO clips (text, html, rtf, copied_at) VALUES (?, ?, ?, ?)
                ON CONFLICT(text) DO UPDATE SET
                    copied_at = excluded.copied_at,
                    html = CASE WHEN excluded.html IS NULL AND excluded.rtf IS NULL
                                THEN html ELSE excluded.html END,
                    rtf = CASE WHEN excluded.html IS NULL AND excluded.rtf IS NULL
                               THEN rtf ELSE excluded.rtf END
                RETURNING id
                """,
                (text, clip.html, clip.rtf, now.isoformat(timespec="microseconds")),
            ).fetchone()
        self.changed()
        return row[0]

    def get(self, clip_id: int) -> Clip | None:
        row = self.db.execute(
            "SELECT text, html, rtf FROM clips WHERE id = ?", (clip_id,)
        ).fetchone()
        return Clip(*row) if row else None

    def list(self, search: str = "") -> list[tuple]:
        """Rows of (id, preview, copied_at, pinned, length): pinned first, then newest.

        Only the start of each clip is loaded, so a long history stays light.
        """
        where, args = ("WHERE matches(?, text)", (search.casefold(),)) if search else ("", ())
        return self.db.execute(
            f"SELECT id, substr(text, 1, 500), copied_at, pinned, length(text) FROM clips "
            f"{where} ORDER BY pinned DESC, copied_at DESC", args
        ).fetchall()

    def toggle_pin(self, clip_id: int) -> None:
        with self.db:
            self.db.execute("UPDATE clips SET pinned = 1 - pinned WHERE id = ?", (clip_id,))
        self.changed()

    def delete(self, clip_id: int) -> None:
        with self.db:
            self.db.execute("DELETE FROM clips WHERE id = ?", (clip_id,))
        self.changed()

    def clear_unpinned(self) -> None:
        with self.db:
            self.db.execute("DELETE FROM clips WHERE pinned = 0")
        self.changed()

    def get_setting(self, key: str, default: str) -> str:
        row = self.db.execute("SELECT value FROM settings WHERE key = ?", (key,)).fetchone()
        return row[0] if row else default

    def set_setting(self, key: str, value: str) -> None:
        with self.db:
            self.db.execute("INSERT OR REPLACE INTO settings VALUES (?, ?)", (key, value))

    def changed(self) -> None:
        """Update notes.txt now, or let the app group several changes together."""
        self.dirty = True
        if self.on_change:
            self.on_change()
        else:
            self.export()

    def export(self) -> None:
        """Rewrite notes.txt to match the saved clips, one clip at a time."""
        if not self.dirty:
            return
        temp = self.notes_file.with_suffix(".tmp")
        try:
            with temp.open("w", encoding="utf-8") as file:
                for i, (text, copied_at, pinned) in enumerate(self.db.execute(
                        "SELECT text, copied_at, pinned FROM clips "
                        "ORDER BY pinned DESC, copied_at DESC")):
                    when = datetime.fromisoformat(copied_at).strftime("%d %b %Y %H:%M")
                    body = text.replace("\r\n", "\n").rstrip()
                    file.write("\n" * (i > 0) +
                               f"--- {when}{'  [pinned]' if pinned else ''} ---\n{body}\n")
            os.replace(temp, self.notes_file)
            self.dirty = False
        except OSError:
            # Keep dirty set so the next attempt reads the latest database state.
            try:
                temp.unlink(missing_ok=True)
            except OSError:
                pass  # The directory itself may be unavailable.
