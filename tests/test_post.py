"""Unit tests for ladder-post.py — the 369 Task Post dashboard."""

import importlib.util
import json
import os
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_spec = importlib.util.spec_from_file_location(
    "ladder_post", os.path.join(ROOT, "ladder-post.py"))
post = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(post)

RESULT = {"task": "T <script>", "file": "a.txt", "stamp": 8,
          "stamp_words": "Fail", "layers_stood": 2,
          "rungs_witnessed": [1, 2], "rungs_recorded": [5],
          "layers": [{"name": "evidence", "title": "1 · Evidence",
                      "status": "did_not_stand", "limit": "proves x",
                      "commands": [{"command": "grep -q x a.txt",
                                    "exit": 1, "seconds": 0.01,
                                    "output_tail": ""}]}],
          "notes": ["a note"], "diffs": [], "consultations": []}


class PostTests(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp(prefix="post-unit-")

    def put(self, name, text):
        path = os.path.join(self.d, name)
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(text)
        return path

    def test_unreadable_is_shown_not_skipped(self):
        self.put("good.json", json.dumps(RESULT))
        self.put("broken.json", "{")
        self.put("other.json", json.dumps({"hello": 1}))
        entries = post.load([self.d])
        self.assertEqual(len(entries), 3)
        page = post.render(entries)
        self.assertEqual(page.count("sx\">Unreadable</span>"), 2)
        self.assertIn("not a ladder result", page)

    def test_escapes_and_marks(self):
        page = post.render(post.load([self.put("r.json",
                                               json.dumps(RESULT))]))
        self.assertNotIn("<script>", page)
        self.assertIn("T &lt;script&gt;", page)
        self.assertIn('class="rung r"', page)    # rung 5 recorded
        self.assertIn('class="rung st"', page)   # rung 8 the stamp
        self.assertIn("did not stand", page)

    def test_empty_directory_is_named(self):
        entries = post.load([self.d])
        self.assertEqual(entries[0][2], "the directory holds no .json files")

    def test_unknown_status_is_not_rendered_as_html(self):
        payload = dict(RESULT)
        payload["layers"] = [dict(RESULT["layers"][0],
                                   status='<script>alert("x")</script>')]
        page = post.render(post.load([self.put("bad-status.json",
                                               json.dumps(payload))]))
        self.assertIn("invalid status", page)
        self.assertNotIn("<script>", page)

    def test_main_exit_codes(self):
        good = self.put("g.json", json.dumps(RESULT))
        out = os.path.join(self.d, "p.html")
        self.assertEqual(post.main(["x", good, "-o", out]), 0)
        self.assertTrue(os.path.exists(out))
        bad = self.put("b.json", "nope")
        self.assertEqual(post.main(["x", good, bad, "-o", out]), 1)


if __name__ == "__main__":
    unittest.main()
