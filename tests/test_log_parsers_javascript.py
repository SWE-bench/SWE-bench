from swebench.harness.constants import FAIL_TO_PASS, PASS_TO_PASS, TestStatus
from swebench.harness.grading import get_eval_tests_report
from swebench.harness.log_parsers.javascript import parse_log_jest


class TestParseLogJest:
    """Tests for parse_log_jest used by Jest-based JS/TS repos."""

    def test_parse_pass_and_fail(self):
        """Test parsing normal verbose Jest output."""
        log = """✓ adds two numbers (2 ms)
✕ subtracts two numbers
○ skipped skipped test
"""
        result = parse_log_jest(log, test_spec=None)

        assert len(result) == 3
        assert result["adds two numbers"] == TestStatus.PASSED.value
        assert result["subtracts two numbers"] == TestStatus.FAILED.value
        assert result["skipped test"] == TestStatus.SKIPPED.value

    def test_skipped_title_matches_executed_title(self):
        log = """✓ fixed
○ skipped unchanged
○ skipped still broken
○ plain title
"""
        result = parse_log_jest(log, test_spec=None)
        assert result["unchanged"] == TestStatus.SKIPPED.value
        assert result["plain title"] == TestStatus.SKIPPED.value
        report = get_eval_tests_report(
            result,
            {FAIL_TO_PASS: ["fixed", "still broken"], PASS_TO_PASS: ["unchanged"]},
        )
        assert report[FAIL_TO_PASS]["failure"] == ["still broken"]
        assert report[PASS_TO_PASS]["success"] == ["unchanged"]

    def test_skipped_duplicate_does_not_hide_executed_tests(self):
        # Different describe blocks may contain the same title.
        log = """✕ broken
✓ fixed
○ skipped broken
○ skipped fixed
"""
        assert parse_log_jest(log, test_spec=None) == {
            "broken": TestStatus.FAILED.value,
            "fixed": TestStatus.PASSED.value,
        }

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
