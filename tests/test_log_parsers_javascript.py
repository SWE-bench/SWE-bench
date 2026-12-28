from swebench.harness.log_parsers.javascript import parse_log_jest, parse_plotly_js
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


class TestParsePlotlyJs:
    def test_sibling_suites_keep_distinct_test_names(self):
        log = """  - plot_api :
    - restyle :
      * updates : ok
    - relayout :
      * updates : FAILED
  - subplot :
    - restyle :
      * updates : ok
    - relayout :
      * updates : ok
"""
        assert parse_plotly_js(log, test_spec=None) == {
            "plot_api.restyle.updates": TestStatus.PASSED.value,
            "plot_api.relayout.updates": TestStatus.FAILED.value,
            "subplot.restyle.updates": TestStatus.PASSED.value,
            "subplot.relayout.updates": TestStatus.PASSED.value,
        }

    def test_test_outside_nested_suite_keeps_parent(self):
        log = """  - plot_api :
    - restyle :
      * updates : ok
    * resets : ok
"""
        assert parse_plotly_js(log, test_spec=None) == {
            "plot_api.restyle.updates": TestStatus.PASSED.value,
            "plot_api.resets": TestStatus.PASSED.value,
        }
