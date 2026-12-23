"""Run the actual Bash entry point and trusted reporter against local Git objects."""

import os
from pathlib import Path
import subprocess
import sys
import unittest

from history import AFTER, BEFORE, History

ACTION = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ACTION / "contracts"))
from pull_request import report


class ActionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.repo = History()
        cls.ids = cls.repo.example()
        # The reviewer's working directory must never supply its Python modules.
        for name in ("sitecustomize.py", "rattle_contracts.py", "contracts/pull_request.py"):
            path = cls.repo.root / name
            path.parent.mkdir(exist_ok=True)
            path.write_text('raise RuntimeError("checkout imported")\n', encoding="utf-8")

    def review(self, base, head, fail="false", expected=0):
        summary = self.repo.root / f"{self._testMethodName}-{fail}.md"
        env = {
            **os.environ,
            "GITHUB_ACTION_PATH": str(ACTION),
            "GITHUB_STEP_SUMMARY": str(summary),
            "RATTLE_BASE": base,
            "RATTLE_HEAD": head,
            "RATTLE_FAIL_ON_CHANGE": fail,
            "PYTHONPATH": str(self.repo.root),
        }
        result = subprocess.run(
            ["bash", str(ACTION / "contracts/review.sh")],
            cwd=self.repo.root, env=env, capture_output=True, encoding="utf-8",
        )
        self.assertEqual(result.returncode, expected, result.stderr)
        self.assertEqual(result.stdout, "")
        if expected == 2:
            self.assertFalse(summary.exists())
            return result.stderr
        self.assertEqual(result.stderr, "")
        return summary.read_text(encoding="utf-8")

    def compare(self, before, after):
        base = self.repo.snapshot(before)
        head = self.repo.snapshot(after, base)
        return report(self.repo.root, base, head)

    def test_default_summary_uses_the_action_reader_and_commit_data(self):
        text = self.review(self.ids["base"], self.ids["head"])
        self.assertIn("2 of 2 changed", text)
        self.assertIn("@@ reserve modified (requires) @@", text)
        self.assertIn("-    3  requires room { used + extra ≤ 16 }", text)
        self.assertIn("+    3  requires room { used + extra ≤ 15 }", text)
        self.assertIn("@@ type Size modified @@", text)
        self.assertIn("+    1  pub type Size = u16;", text)

    def test_strict_mode_preserves_the_summary_and_fails_on_changes(self):
        text = self.review("base", "topic", "true", expected=1)
        self.assertEqual(text, self.review("HEAD^", "HEAD"))

    def test_strict_mode_passes_body_edits_and_plain_helpers(self):
        self.assertIn("No contract changes in 1", self.review("base", "body", "true"))
        before = "impl A { pub fn f(&self) -> u8 ensures { result ≡ 1 } { 1 } }"
        after = before.replace("{ 1 } }", "{ 2 - 1 } fn helper() {} }")
        _, changed, unreadable = self.compare({"a.rt": before}, {"a.rt": after})
        self.assertEqual((changed, unreadable), (0, 0))

    def test_unreadable_files_have_no_false_clean_verdict(self):
        base = self.repo.snapshot({})
        head = self.repo.snapshot({"broken.rt": "fn broken( {", "binary.rt": b"\xff"}, base)
        text = self.review(base, head)
        self.assertIn("Review incomplete. Could not read 2 of 2", text)
        self.assertNotIn("No contract changes", text)
        self.assertEqual(text, self.review(base, head, "true", expected=1))

    def test_missing_input_is_a_setup_error(self):
        self.assertIn("both base and head", self.review("", "", expected=2))

    def test_truncated_modifier_cannot_crash_or_pass_review(self):
        base = self.repo.snapshot({})
        head = self.repo.snapshot({"unfinished.rt": "pub fn"}, base)
        text = self.review(base, head, "true", expected=1)
        self.assertIn("Review incomplete", text)
        self.assertIn("unfinished.rt:1:", text)

    def test_unknown_commit_is_a_setup_error(self):
        self.assertIn("fetch-depth", self.review("0" * 40, "topic", expected=2))

    def test_invalid_fail_mode_is_a_setup_error(self):
        self.assertIn("true or false", self.review("base", "topic", "yes", expected=2))

    def test_unrelated_histories_do_not_report_a_clean_diff(self):
        other = self.repo.snapshot({"other.rt": BEFORE})
        self.assertIn("common ancestor", self.review(other, "topic", expected=2))

    def test_changes_on_the_base_branch_are_excluded(self):
        initial = self.repo.snapshot({"a.rt": BEFORE})
        newer_base = self.repo.snapshot({"a.rt": AFTER}, initial)
        head = self.repo.snapshot({"a.rt": BEFORE, "b.rt": "pub fn other() {}"}, initial)
        text = self.review(newer_base, head)
        self.assertIn("@@ other added", text)
        self.assertNotIn("reserve", text)

    def test_renames_and_non_rattle_files(self):
        text, changed, unreadable = self.compare(
            {"a.rt": BEFORE}, {"file with spaces.rt": BEFORE, "notes.txt": "pub fn other() {}"},
        )
        self.assertEqual((changed, unreadable), (0, 0))
        self.assertIn("No contract changes in 1", text)

    def test_removed_guarantees_and_files(self):
        after = BEFORE.replace("    ensures exact { result ≡ used + extra }\n", "")
        text, changed, unreadable = self.compare(
            {"a.rt": BEFORE, "gone.rt": "fn g() requires { ⊤ } {}"}, {"a.rt": after},
        )
        self.assertEqual((changed, unreadable), (2, 0))
        self.assertIn("-    4  ensures exact { result ≡ used + extra }", text)
        self.assertIn("@@ g removed @@", text)

    def test_alias_only_edits_keep_both_paths_and_line_numbers(self):
        text, changed, unreadable = self.compare(
            {"wire.rt": "pub type Size = u16;", "a b.rt": "pub type Size = u16;"},
            {"wire.rt": "pub type Size = u32;", "a b.rt": "\npub type Size = u64;"},
        )
        self.assertEqual((changed, unreadable), (2, 0))
        self.assertIn("--- wire.rt\n+++ wire.rt", text)
        self.assertIn("--- a b.rt\n+++ a b.rt", text)
        self.assertEqual(text.count("-    1  pub type Size = u16;"), 2)
        self.assertIn("+    2  pub type Size = u64;", text)

    def test_mixed_declarations_have_one_header(self):
        text, changed, unreadable = self.compare(
            {"types.rt": "type Large = u64;\nfn load() ensures { true } {}"},
            {"types.rt": "type Small = u8;\nfn load() ensures { false } {}"},
        )
        self.assertEqual((changed, unreadable), (1, 0))
        self.assertEqual(text.count("+++ types.rt"), 1)
        self.assertIn("-    1  type Large = u64;", text)
        self.assertIn("+    1  type Small = u8;", text)
        self.assertIn("@@ load modified", text)

    def test_public_and_total_functions_need_no_explicit_clauses(self):
        text, _, _ = self.compare({"total.rt": "#![total]\n"}, {
            "total.rt": "#![total]\nfn inverse() {}",
            "api.rt": "#[total]\nfn bounded() {}\npub fn api() {}\nfn helper() {}",
        })
        for name in ("inverse", "bounded", "api"):
            self.assertIn(f"@@ {name} added", text)
        self.assertNotIn("@@ helper", text)

    def test_large_declaration_keeps_the_changed_lines(self):
        fields = "".join(f"    field{i}: u16,\n" for i in range(100))
        source = "pub struct S {\n" + fields + "}\n"
        text, _, _ = self.compare({"long.rt": source},
                                  {"long.rt": source.replace("field99: u16", "field99: u64")})
        self.assertIn("-  101      field99: u16,", text)
        self.assertIn("+  101      field99: u64,", text)
        self.assertLess(len(text), 1500)

    def test_markdown_fences_enclose_backticks_in_the_source(self):
        after = AFTER.replace("≤ 15 }", "≤ 15 -- ```\n    }")
        text, _, _ = self.compare({"a.rt": BEFORE}, {"a.rt": after})
        self.assertIn("````diff", text)


if __name__ == "__main__":
    unittest.main()
