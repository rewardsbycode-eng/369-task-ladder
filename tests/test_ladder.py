"""Unit tests for ladder.py — the pieces the circuit cannot reach fast.

The circuit (ladder-circuit.py) proves the runner end to end through
its command line. These tests pin the inner pieces: the config
grammar, the naming law, the command runner's failure paths, and the
card's escaping. Standard library only:

    python3 -m unittest discover -s tests -v
"""

import importlib.util
import os
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
_spec = importlib.util.spec_from_file_location(
    "ladder", os.path.join(ROOT, "ladder.py"))
ladder = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(ladder)

GOOD = """task: "t"
file: docs/claim.txt
layers:
  evidence:
    - "true"
  corroboration:
    - "true"
  consistency:
    - "true"
"""


def cfg_with(extra_top="", layers=None):
    body = GOOD if layers is None else layers
    return extra_top + body


class UnquoteTests(unittest.TestCase):
    def test_one_pair_only(self):
        # The v7 bug: strip('"').strip("'") ate the command's own quote.
        self.assertEqual(ladder._unquote("\"grep -q 'x'\""), "grep -q 'x'")
        self.assertEqual(ladder._unquote("'echo \"hi\"'"), 'echo "hi"')

    def test_escapes(self):
        self.assertEqual(ladder._unquote(r'"a \"b\" c"'), 'a "b" c')
        self.assertEqual(ladder._unquote("'it''s'"), "it's")

    def test_unquoted_kept(self):
        self.assertEqual(ladder._unquote("  plain value "), "plain value")

    def test_comment_only_when_asked(self):
        self.assertEqual(ladder._unquote("x.txt # note", comments=True),
                         "x.txt")
        self.assertEqual(ladder._unquote("echo a # b"), "echo a # b")
        self.assertEqual(ladder._unquote('"x # y" # z', comments=True),
                         "x # y")

    def test_unclosed_quote_refused(self):
        with self.assertRaises(ladder.ConfigError):
            ladder._unquote('"open')

    def test_text_after_quote_refused(self):
        with self.assertRaises(ladder.ConfigError):
            ladder._unquote('"a" b')


class ParseConfigTests(unittest.TestCase):
    def refused(self, text, fragment):
        with self.assertRaises(ladder.ConfigError) as ctx:
            ladder.parse_config(text)
        self.assertIn(fragment, str(ctx.exception))

    def test_good(self):
        cfg = ladder.parse_config(GOOD)
        self.assertEqual(cfg["task"], "t")
        self.assertEqual(cfg["layers"]["evidence"], ["true"])
        self.assertFalse(cfg["models_together"])

    def test_missing_required(self):
        self.refused(GOOD.replace('task: "t"\n', ""), "task")

    def test_empty_file_refused(self):
        self.refused(GOOD.replace("file: docs/claim.txt", "file:"),
                     "empty")

    def test_duplicate_key(self):
        self.refused(GOOD + "task: again\n", "given twice")

    def test_duplicate_section(self):
        self.refused(GOOD + "layers:\n  evidence:\n    - \"x\"\n",
                     "given twice")

    def test_duplicate_layer(self):
        text = GOOD.replace('  consistency:\n    - "true"\n',
                            '  evidence:\n    - "false"\n'
                            '  consistency:\n    - "true"\n')
        self.refused(text, "given twice")

    def test_unknown_layer(self):
        self.refused(GOOD.replace("consistency", "vibes"), "unknown layer")

    def test_missing_layer(self):
        self.refused(GOOD.replace('  consistency:\n    - "true"\n', ""),
                     "consistency")

    def test_tab_refused(self):
        self.refused(GOOD.replace('  evidence:', '\tevidence:'), "tab")

    def test_models_together_must_be_bool(self):
        self.refused("models_together: yes\n" + GOOD, "true or false")
        cfg = ladder.parse_config("models_together: TRUE\n" + GOOD)
        self.assertTrue(cfg["models_together"])

    def test_models_cap_and_duplicates(self):
        four = "models:\n" + "".join(f"  - m{i}\n" for i in range(4))
        self.refused(four + GOOD, "at most 3")
        self.refused("models:\n  - a\n  - a\n" + GOOD, "named twice")

    def test_versions_rules(self):
        self.refused("versions:\n  - label: v1\n" + GOOD, "names no source")
        self.refused("versions:\n  - label: v1\n    local: a\n"
                     "    git: HEAD\n" + GOOD, "two sources")
        self.refused("versions:\n  - label: v1\n    github: nope\n" + GOOD,
                     "owner/repo@ref")
        self.refused("versions:\n  - label: v1\n    local: a\n"
                     "  - label: v1\n    local: b\n" + GOOD, "repeat")
        many = "versions:\n" + "".join(
            f"  - label: v{i}\n    local: c-v{i}.txt\n" for i in range(4))
        self.refused(many + GOOD, "at most 3 files")

    def test_history(self):
        cfg = ladder.parse_config("history:\n  - retry\n" + GOOD)
        self.assertEqual(cfg["history"], ["retry"])
        self.refused("history:\n  - prayed\n" + GOOD, "unknown history")

    def test_inline_comment_on_scalar(self):
        cfg = ladder.parse_config(
            GOOD.replace("file: docs/claim.txt",
                         "file: docs/claim.txt  # the one file"))
        self.assertEqual(cfg["file"], "docs/claim.txt")


class NamingLawTests(unittest.TestCase):
    SAME = ["claim.txt", "claim-v1.txt", "claim_v2.txt", "claim2.txt",
            "claim-2026-12-04.txt", "claim_20261205.txt", "1-claim.txt",
            "claim.txt.bak", "claim.txt.~1~", "claim.txt.orig",
            "claim-V01.txt", "docs/claim_v02.txt"]
    OTHER = ["claim-final.txt", "other-v1.txt", "claim.md"]

    def test_versions_of_claim(self):
        for name in self.SAME:
            with self.subTest(name=name):
                self.assertEqual(ladder.stem_of(name), ("claim", ".txt"))

    def test_words_are_names(self):
        for name in self.OTHER:
            with self.subTest(name=name):
                self.assertNotEqual(ladder.stem_of(name), ("claim", ".txt"))

    def test_number_only_name_keeps_stem(self):
        self.assertEqual(ladder.stem_of("2026.txt")[0], "2026")


class RunCommandTests(unittest.TestCase):
    def test_exit_and_output(self):
        code, out, secs = ladder.run_command("echo hi; exit 3", ".")
        self.assertEqual((code, out), (3, "hi"))
        self.assertGreaterEqual(secs, 0)

    def test_timeout_is_a_failed_command(self):
        code, out, _ = ladder.run_command("sleep 5", ".", timeout=1)
        self.assertEqual(code, 124)
        self.assertIn("timed out", out)

    def test_missing_cwd_is_a_failed_command(self):
        code, out, _ = ladder.run_command("true", "/no/such/dir/here")
        self.assertEqual(code, 127)
        self.assertIn("could not be started", out)


class ConsultTests(unittest.TestCase):
    def setUp(self):
        self.old = os.environ.get("MODEL_RUNNER")

    def tearDown(self):
        if self.old is None:
            os.environ.pop("MODEL_RUNNER", None)
        else:
            os.environ["MODEL_RUNNER"] = self.old

    def test_empty_answer_is_no_answer(self):
        os.environ["MODEL_RUNNER"] = "cat > /dev/null"
        with self.assertRaises(OSError) as ctx:
            ladder.consult_model("m", "prompt")
        self.assertIn("empty", str(ctx.exception))

    def test_runner_failure_carries_stderr(self):
        os.environ["MODEL_RUNNER"] = "echo 'model not found' >&2; exit 1"
        with self.assertRaises(OSError) as ctx:
            ladder.consult_model("m", "prompt")
        self.assertIn("model not found", str(ctx.exception))


class CardTests(unittest.TestCase):
    def run_in(self, files, config):
        d = tempfile.mkdtemp(prefix="ladder-unit-")
        for rel, text in files.items():
            path = os.path.join(d, rel)
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "w", encoding="utf-8") as fh:
                fh.write(text)
        cfg = ladder.parse_config(config)
        return cfg, ladder.run_task(cfg, d, allow_models=False)

    def test_helpers(self):
        self.assertEqual(ladder._cell("a|b\nc<d>"), "a\\|b c&lt;d&gt;")
        self.assertEqual(ladder._code("x`y"), "``x`y``")
        self.assertEqual(ladder._fence("```\nx")[0], "````")
        self.assertEqual(ladder._fence("plain", "diff")[0], "```diff")

    def test_pass_card_and_data(self):
        cfg, r = self.run_in({"docs/claim.txt": "ok\n"}, GOOD)
        card = ladder.render_card(cfg, r, "Self-test: SKIPPED", 0.5)
        self.assertIn("### Rung 7 — Pass", card)
        self.assertIn("| ✔ | — | ✔ | — | — | — | ◆ | — | — |", card)
        data = ladder.result_data(cfg, r, "Self-test: SKIPPED", 0, 0.5)
        self.assertEqual(data["stamp"], 7)
        self.assertEqual(data["rungs_witnessed"], [1, 3])
        self.assertEqual([l["status"] for l in data["layers"]],
                         ["stood"] * 3)

    def test_unread_file_not_attempted(self):
        cfg, r = self.run_in({}, "history:\n  - redo\n" + GOOD)
        card = ladder.render_card(cfg, r, "Self-test: SKIPPED")
        self.assertIn("NOT ATTEMPTED", card)
        self.assertNotIn("DID NOT STAND", card)
        self.assertIn("✎", card)      # rung 6 recorded, not witnessed
        data = ladder.result_data(cfg, r, "x", 1)
        self.assertEqual(data["rungs_recorded"], [6])
        self.assertEqual(data["rungs_witnessed"], [])
        self.assertTrue(all(c["exit"] is None
                            for l in data["layers"] for c in l["commands"]))

    def test_notes_are_not_swallowed_by_html(self):
        # v7 put a note right after </details> with no blank line; in
        # GitHub markdown the note then rendered as raw HTML text.
        text = GOOD.replace('consistency:\n    - "true"',
                            'consistency:\n    - "false"')
        cfg, r = self.run_in(
            {"docs/claim.txt": "new\n", "docs/claim-v1.txt": "old\n"},
            "versions:\n  - label: v1\n    local: docs/claim-v1.txt\n"
            + text)
        card = ladder.render_card(cfg, r, "Self-test: SKIPPED")
        self.assertIn("</details>\n\n", card)


class SelftestTests(unittest.TestCase):
    def test_selftest_passes(self):
        ok, line = ladder.selftest()
        self.assertTrue(ok, line)


if __name__ == "__main__":
    unittest.main()
