"""Exercise the desktop UI with temporary notes and a simulated clipboard."""
import runpy
import tempfile
import tkinter as tk
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

import clipboard
from store import Store

App = runpy.run_path(str(Path(__file__).with_name("copynotes.pyw")))["App"]


class DesktopTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.store = Store(Path(temp.name))
        self.addCleanup(self.store.db.close)
        self.root = tk.Tk()
        self.root.withdraw()
        self.addCleanup(self.root.destroy)
        self.seq = self.enterContext(patch.object(clipboard, "sequence", return_value=10))
        self.write = self.enterContext(patch.object(clipboard, "write"))
        self.app = App(self.root, self.store)

    def test_clear_retries_locked_deletion_immediately_and_keeps_pins(self):
        store, app = self.store, self.app
        store.toggle_pin(store.add(clipboard.Clip("pinned")))
        store.add(clipboard.Clip("temporary"))
        key = store.add(clipboard.Clip("deleted"))
        app.refresh(select=key)
        app.export()
        with patch("store.os.replace", side_effect=PermissionError):
            app.delete()
        self.assertIsNone(store.get(key))
        self.assertTrue(app.export_warning.winfo_manager())
        timer = app.export_timer
        self.assertIsNotNone(timer)
        with patch("tkinter.messagebox.askyesno", return_value=True):
            app.clear()
        self.assertNotIn(timer, self.root.tk.call("after", "info"))
        self.assertIsNone(app.export_timer)
        self.assertFalse(app.export_warning.winfo_manager())
        text = store.notes_file.read_text()
        self.assertIn("pinned", text)
        self.assertNotIn("temporary", text)
        self.assertNotIn("deleted", text)

    def test_restart_recovers_from_windows_file_lock(self):
        store = self.store
        store.add(clipboard.Clip("removed"))
        self.app.export()
        with store.notes_file.open("rb") as locked:
            store.clear_unpinned()
            self.assertFalse(self.app.export(closing=True))
            self.assertIsNone(self.app.export_timer)
            self.assertIn(b"removed", locked.read())
            reopened = Store(store.notes_file.parent)
            self.addCleanup(reopened.db.close)
            self.assertTrue(reopened.dirty)
            root = tk.Toplevel(self.root)
            root.withdraw()
            restarted = App(root, reopened)
            self.assertIsNotNone(restarted.export_timer)
        self.assertTrue(restarted.export())
        self.assertIsNone(restarted.export_timer)
        self.assertEqual(store.notes_file.read_bytes(), b"")

    def test_export_recovers_after_lock_without_another_copy(self):
        store, app = self.store, self.app
        store.add(clipboard.Clip("expired"))
        store.toggle_pin(store.add(clipboard.Clip("kept")))
        store.db.execute("UPDATE clips SET copied_at = '2000-01-01T00:00:00.000000'")
        app.export()
        with patch("store.os.replace", side_effect=PermissionError), patch("os.startfile") as launch:
            store.set_retention(1)
            app.open_notes()
            launch.assert_not_called()
            self.assertIn("expired", store.notes_file.read_text())
            self.assertFalse(store.notes_file.with_suffix(".tmp").exists())
            self.assertEqual(app.export_warning.winfo_manager(), "pack")
            for _ in range(7):
                previous = app.export_timer
                app.export()
                self.assertNotIn(previous, self.root.tk.call("after", "info"))
            self.assertEqual(app.retry_ms, 60000)
            callback = self.root.tk.call("after", "info", app.export_timer)[0]
        self.root.tk.call(callback)
        self.assertIsNone(app.export_timer)
        self.assertFalse(app.export_warning.winfo_manager())
        self.assertNotIn("expired", store.notes_file.read_text())
        self.assertIn("kept", store.notes_file.read_text())

    def test_expiry_requires_confirmation_and_refreshes_hidden_clips(self):
        key = self.store.add(clipboard.Clip("old clip"))
        self.store.db.execute("UPDATE clips SET copied_at = '2000-01-01T00:00:00.000000'")
        self.app.export()
        self.app.search.set("no match")
        with patch("tkinter.messagebox.askyesno", side_effect=[False, True]):
            self.app.retention.set("1 day")
            self.app.change_retention()
            self.assertEqual(self.app.retention.get(), "Forever")
            self.assertIsNotNone(self.store.get(key))
            self.app.retention.set("1 day")
            self.app.change_retention()
        self.assertIsNone(self.store.get(key))
        self.assertEqual(self.store.notes_file.read_text(), "")
        self.assertEqual(self.store.days, 1)

    def test_shortcut_conflict_and_retry_preserve_pause_and_preference(self):
        app = self.app
        self.store.set_setting("hotkey", "1")
        app.shortcut = Mock(watching=True)
        app.shortcut.enable.side_effect = [False, True, True, False]
        app.set_shortcut()
        self.assertFalse(app.hotkey.get())
        self.assertEqual(self.store.get_setting("hotkey", ""), "1")
        app.change_pause()
        self.assertEqual(app.capture_status.get(), "Saving paused  |  Ctrl+Shift+V unavailable")
        app.hotkey.set(True)
        app.set_shortcut()
        self.assertEqual(app.capture_status.get(), "Saving paused  |  Ctrl+Shift+V on")
        app.hotkey.set(False)
        app.set_shortcut()
        self.assertTrue(app.hotkey.get())
        self.assertEqual(self.store.get_setting("hotkey", ""), "1")
        app.hotkey.set(False)
        app.set_shortcut()
        self.assertEqual(self.store.get_setting("hotkey", ""), "0")
        self.assertEqual(app.capture_status.get(), "Saving paused  |  Ctrl+Shift+V off")

    def test_clipboard_listener_failure_remains_visible(self):
        self.app.shortcut = Mock(watching=False)
        self.app.shortcut.enable.return_value = True
        self.app.set_shortcut()
        self.app.status.set("Copied.")
        self.assertIn("Clipboard unavailable", self.app.capture_status.get())

    def test_filters_and_search(self):
        a = self.app
        key = self.store.add(clipboard.Clip("https://example.org"))
        self.store.add(clipboard.Clip("Another note"))
        a.switch("link")
        self.assertEqual(list(a.rows), [key])
        a.pin()
        a.switch("pin")
        self.assertEqual(a.active, key)
        a.search.set("missing")
        self.assertIsNone(a.active)
        a.switch("today")
        self.assertEqual(len(a.rows), 2)
        a.search.set("ANOTHER")
        self.assertEqual(len(a.rows), 1)

    def test_edited_copy_preserves_source(self):
        a = self.app
        key = self.store.add(clipboard.Clip("Original", b"<b>Original</b>"))
        a.refresh()
        a.editor(True)
        dialog = next(w for w in self.root.winfo_children() if isinstance(w, tk.Toplevel))
        field = next(w for w in dialog.winfo_children() if isinstance(w, tk.Text))
        field.insert("end", " edited")
        dialog.update()
        dialog.event_generate("<Control-s>")
        self.assertEqual(self.store.get(a.active).text, "Original edited")
        self.assertEqual(self.store.get(key).html, b"<b>Original</b>")
        self.write.assert_not_called()

    def test_toggle_tracks_clipboard_and_respects_pause(self):
        a = self.app
        rich = clipboard.Clip("One", b"<b>One</b>")
        self.seq.return_value = 11
        with patch.object(clipboard, "read", return_value=rich):
            a.check_clipboard()
        self.write.assert_called_once_with(a.hwnd, rich, False)
        other = self.store.add(clipboard.Clip("Two"))
        a.refresh(select=other)
        a.change_mode(1)
        self.write.assert_called_with(a.hwnd, rich, True)
        a.change_pause()
        self.seq.return_value = 12
        a.check_clipboard()
        a.change_mode(0)
        self.assertEqual(self.write.call_count, 2)

    def test_picker_search_navigation_and_format_override(self):
        import quickpaste
        self.store.add(clipboard.Clip("First item", b"<b>First item</b>"))
        self.store.add(clipboard.Clip("Second item"))
        self.store.add(clipboard.Clip("Other"))
        with patch.object(quickpaste.user, "GetForegroundWindow", return_value=123), \
             patch.object(quickpaste.user, "SetForegroundWindow"), \
             patch.object(quickpaste, "handle", return_value=123):
            self.app.open_picker(123)
            picker = self.app.picker
            picker.query.set("ITEM")
            self.assertEqual(len(picker.ids), 2)
            picker.move(1)
            picker.toggle()
            picker.choose()
            self.assertEqual(self.write.call_args.args[1].text, "First item")
            self.assertTrue(self.write.call_args.args[2])
            self.assertFalse(self.app.formatting.get())
            self.assertIsNone(self.app.picker)

    def test_picker_skips_delivery_after_focus_or_clipboard_change(self):
        import quickpaste
        with patch.object(quickpaste.user, "GetForegroundWindow", return_value=123), \
             patch.object(quickpaste.user, "SetForegroundWindow"), \
             patch.object(quickpaste, "paste") as paste:
            self.app.open_picker(123)
            picker = self.app.picker
            picker.cancel()
            self.write.assert_not_called()
            picker.deliver(9, 0)
            picker.target = 456
            picker.deliver(10, 0)
            paste.assert_not_called()

    def test_minimised_copy_is_saved_and_shown_on_restore(self):
        a = self.app
        self.seq.return_value = 11
        with patch.object(clipboard, "read", return_value=clipboard.Clip("Later")), \
             patch.object(self.root, "state", return_value="iconic"):
            a.check_clipboard()
        self.assertEqual(self.store.list()[0][1], "Later")
        self.assertEqual(a.rows, {})
        a.restored(type("Event", (), {"widget": self.root}))
        self.assertEqual(len(a.rows), 1)

    def test_notes_file_updates_are_grouped(self):
        for i in range(5):
            self.store.add(clipboard.Clip(f"Item {i}"))
        self.assertNotIn("Item", self.store.notes_file.read_text("utf-8"))
        self.app.export()
        self.assertEqual(self.store.notes_file.read_text("utf-8").count("Item"), 5)

    def test_busy_clipboard_is_retried(self):
        self.seq.return_value = 11
        with patch.object(self.root, "after") as schedule, patch.object(clipboard, "read", side_effect=clipboard.ClipboardBusy):
            self.app.handle_copy(1)
        schedule.assert_called_once_with(100, self.app.handle_copy, 0)
        self.assertTrue(self.app.check_pending)
        with patch.object(clipboard, "read", return_value=clipboard.Clip("Saved")):
            self.app.handle_copy(0)
        self.assertEqual(self.store.list()[0][1], "Saved")

    def test_export_warning_stays_visible_across_pause_and_status_updates(self):
        store, app = self.store, self.app
        store.add(clipboard.Clip("keep"))
        app.export()
        store.add(clipboard.Clip("pending"))
        with patch("store.os.replace", side_effect=PermissionError):
            self.assertFalse(app.export())
        self.assertEqual(app.export_warning.winfo_manager(), "pack")
        app.status.set("Copied.")
        app.shortcut = Mock(watching=True)
        app.shortcut.enable.return_value = True
        app.set_shortcut()
        app.change_pause()
        self.assertIn("paused", app.capture_status.get().lower())
        self.assertEqual(app.export_warning.winfo_manager(), "pack")
        self.assertIsNotNone(app.export_timer)
        # Normal status updates must not dismiss the stale-export warning.
        app.status.set("Ready.")
        self.assertEqual(app.export_warning.winfo_manager(), "pack")
        # Once the lock clears, a manual retry removes the warning and timer.
        self.assertTrue(app.export())
        self.assertFalse(app.export_warning.winfo_manager())
        self.assertIsNone(app.export_timer)
