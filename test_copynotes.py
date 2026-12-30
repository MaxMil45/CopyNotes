"""Run with: python -m unittest   (does not touch your clipboard or saved clips)"""
from datetime import datetime, timedelta
import sqlite3
import tempfile
import unittest
from pathlib import Path

import richtext
from clipboard import Clip
from store import Store


class StoreTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.store = Store(Path(temp.name))
        self.addCleanup(self.store.db.close)

    def notes(self):
        return self.store.notes_file.read_text(encoding="utf-8")

    def test_pre_retention_database_in_a_path_with_spaces(self):
        # Schema from the original release, before expiry settings existed.
        folder = self.store.notes_file.parent / "old profile"
        folder.mkdir()
        db = sqlite3.connect(folder / "clips.db")
        try:
            db.executescript("""
                CREATE TABLE clips (id INTEGER PRIMARY KEY AUTOINCREMENT,
                    text TEXT NOT NULL UNIQUE, html BLOB, rtf BLOB,
                    copied_at TEXT NOT NULL, pinned INTEGER NOT NULL DEFAULT 0);
                CREATE TABLE settings (key TEXT PRIMARY KEY, value TEXT);
                INSERT INTO settings VALUES ('hotkey', '0');
                INSERT INTO clips VALUES (4, 'pinned', X'4142', NULL, '2001-01-01T08:30:00', 1);
                INSERT INTO clips VALUES (7, 'older', NULL, X'4344', '2001-01-02T08:30:00', 0);
            """)
        finally:
            db.close()
        for _ in range(2):
            upgraded = Store(folder)
            try:
                self.assertEqual(upgraded.days, 0)
                self.assertEqual(upgraded.get_setting("hotkey", "1"), "0")
                self.assertEqual(upgraded.get(4).html, b"AB")
                self.assertEqual(upgraded.get(7).rtf, b"CD")
                self.assertEqual([row[0] for row in upgraded.list()], [4, 7])
                self.assertIn("older", upgraded.notes_file.read_text())
            finally:
                upgraded.db.close()

    def test_expiry_on_save_and_restart_protects_pins_and_export(self):
        now = datetime(2026, 1, 1)
        self.store.clock = lambda: now
        pinned = self.store.add(Clip("pinned text"))
        self.store.toggle_pin(pinned)
        old = self.store.add(Clip("old text"))
        self.store.set_retention(7)
        now += timedelta(days=7) - timedelta(microseconds=1)
        fresh = self.store.add(Clip("fresh text"))
        self.assertIsNotNone(self.store.get(old))
        now += timedelta(microseconds=1)
        self.store.add(Clip("new text"))
        self.assertIsNone(self.store.get(old))
        self.assertIsNotNone(self.store.get(fresh))
        self.assertNotIn("old text", self.notes())
        now += timedelta(days=7)
        reopened = Store(self.store.notes_file.parent, clock=lambda: now)
        self.addCleanup(reopened.db.close)
        self.assertEqual(reopened.days, 7)
        self.assertEqual([row[0] for row in reopened.list()], [pinned])
        self.assertIn("pinned text", self.notes())
        self.assertNotIn("fresh text", self.notes())

    def test_default_disabled_and_invalid_settings_preserve_clips(self):
        now = datetime(2025, 1, 1)
        self.store.clock = lambda: now
        key = self.store.add(Clip("keep me"))
        self.store.set_retention(30)
        self.store.set_retention(0)
        now += timedelta(days=365)
        self.store.add(Clip("after a year"))
        self.assertIsNotNone(self.store.get(key))
        self.store.set_setting("retention_days", "-1")
        reopened = Store(self.store.notes_file.parent, clock=lambda: now)
        self.addCleanup(reopened.db.close)
        self.assertEqual(reopened.days, 0)
        self.assertIsNotNone(reopened.get(key))

    def test_keeps_formatting_and_writes_plain_notes(self):
        clip = Clip("Café 😀", b"<b>html</b>", b"{rtf}")
        self.assertEqual(self.store.get(self.store.add(clip)), clip)
        self.assertIn("Café 😀", self.notes())
        self.assertNotIn("<b>", self.notes())

    def test_repeat_copy_moves_to_top_and_keeps_formatting(self):
        first = self.store.add(Clip("one", b"<b>one</b>"))
        self.store.add(Clip("two"))
        self.assertEqual(self.store.add(Clip("one")), first)
        self.assertEqual([r[1] for r in self.store.list()], ["one", "two"])
        self.assertEqual(self.store.get(first).html, b"<b>one</b>")

    def test_search_ignores_case_and_wildcards(self):
        self.store.add(Clip("ÉCOLE 100%"))
        self.store.add(Clip("other"))
        self.assertEqual(len(self.store.list("école")), 1)
        self.assertEqual(len(self.store.list("%")), 1)

    def test_clear_keeps_pinned_and_updates_notes(self):
        self.store.toggle_pin(self.store.add(Clip("keep")))
        self.store.add(Clip("secret"))
        self.store.clear_unpinned()
        self.assertEqual([r[1] for r in self.store.list()], ["keep"])
        self.assertNotIn("secret", self.notes())


class RichTextTests(unittest.TestCase):
    def test_styles_and_layout(self):
        pieces = richtext.parse(
            b"<style>x{}</style><h1>Title</h1><p>a <b>bold</b> word</p><ul><li>item</li></ul>")
        self.assertEqual("".join(t for t, _ in pieces), "Title\na bold word\n  •  item\n")
        self.assertIn(("bold", frozenset({"bold"})), pieces)

    def test_normal_weight_wrapper_is_not_bold(self):  # Google Docs does this
        pieces = richtext.parse(b'<b style="font-weight:normal">plain</b>')
        self.assertEqual(pieces, [("plain", frozenset())])


if __name__ == "__main__":
    unittest.main()
