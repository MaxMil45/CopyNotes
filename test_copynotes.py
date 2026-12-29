"""Run with: python -m unittest   (does not touch your clipboard or saved clips)"""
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
