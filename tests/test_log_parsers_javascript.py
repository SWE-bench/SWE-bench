from swebench.harness.log_parsers.javascript import parse_log_jest, parse_log_tap
from swebench.harness.constants import TestStatus


class TestParseLogJest:
    """Tests for parse_log_jest used by Jest-based JS/TS repos."""

    def test_parse_pass_and_fail(self):
        """Test parsing normal verbose Jest output."""
        log = """✓ adds two numbers (2 ms)
✕ subtracts two numbers
○ skipped test
"""
        result = parse_log_jest(log, test_spec=None)

        assert len(result) == 3
        assert result["adds two numbers"] == TestStatus.PASSED.value
        assert result["subtracts two numbers"] == TestStatus.FAILED.value
        assert result["skipped test"] == TestStatus.SKIPPED.value

    def test_same_test_name_stable_with_and_without_duration(self):
        """Jest only prints a "(N ms)" duration suffix above a small timing threshold,
        so the same test can appear with or without it across runs. The captured test
        name must be identical either way, otherwise it silently maps to two different
        dict keys and a real fail->pass transition can be missed."""
        with_duration = "✓ builds the correct query (105 ms)"
        without_duration = "✓ builds the correct query"

        result_with = parse_log_jest(with_duration, test_spec=None)
        result_without = parse_log_jest(without_duration, test_spec=None)

        assert list(result_with.keys()) == ["builds the correct query"]
        assert list(result_with.keys()) == list(result_without.keys())

    def test_strips_leading_and_trailing_whitespace(self):
        """Indentation from nested describe blocks shouldn't leak into the test name."""
        log = "    ✓ works when nested (3 ms)"
        result = parse_log_jest(log, test_spec=None)

        assert result == {"works when nested": TestStatus.PASSED.value}


class TestParseLogTap:
    def test_skip_preserves_test_id_and_grading(self):
        from swebench.harness.constants import FAIL_TO_PASS, PASS_TO_PASS
        from swebench.harness.grading import get_eval_tests_report

        log = """TAP version 13
ok 1 - open
ok 2 - restore # SKIP local only
ok 3 - save # SKIP
ok 4 parse #1235
not ok 5 retry
1..5
"""
        result = parse_log_tap(log, test_spec=None)
        assert result == {
            "- open": TestStatus.PASSED.value,
            "- restore": TestStatus.SKIPPED.value,
            "- save": TestStatus.SKIPPED.value,
            "parse #1235": TestStatus.PASSED.value,
            "retry": TestStatus.FAILED.value,
        }
        report = get_eval_tests_report(
            result, {FAIL_TO_PASS: ["- save"], PASS_TO_PASS: ["- restore"]}
        )
        assert report[FAIL_TO_PASS]["failure"] == ["- save"]
        assert report[PASS_TO_PASS]["success"] == ["- restore"]

    def test_skip_directive_is_case_insensitive_and_requires_a_word_boundary(self):
        result = parse_log_tap("ok 1 load # skip offline\nok 2 handles #skipper", None)
        assert result == {
            "load": TestStatus.SKIPPED.value,
            "handles #skipper": TestStatus.PASSED.value,
        }
