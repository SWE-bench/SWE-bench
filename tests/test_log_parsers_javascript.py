from swebench.harness.log_parsers.javascript import parse_log_jest, parse_log_vitest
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


class TestParseLogVitest:
    def test_numbered_tests_with_and_without_durations(self):
        log = """
 ✓ numbers.test.js > comments 1
 × numbers.test.js > comments 2
 ↓ numbers.test.js > comments 3 [skipped]
 ✓ numbers.test.js > comments 4 32ms
 ✓ numbers.test.js > comments 5 1.5s
"""
        assert parse_log_vitest(log, test_spec=None) == {
            "numbers.test.js > comments 1": TestStatus.PASSED.value,
            "numbers.test.js > comments 2": TestStatus.FAILED.value,
            "numbers.test.js > comments 3": TestStatus.SKIPPED.value,
            "numbers.test.js > comments 4": TestStatus.PASSED.value,
            "numbers.test.js > comments 5": TestStatus.PASSED.value,
        }
