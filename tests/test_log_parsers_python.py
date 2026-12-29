from swebench.harness.log_parsers.python import parse_log_seaborn, parse_log_sympy
from swebench.harness.constants import TestStatus


class TestParseLogSeaborn:
    """Tests for parse_log_seaborn used by mwaskom/seaborn."""

    def test_parse_pass_and_fail(self):
        """Test parsing the three supported line formats."""
        log = """\
test_a.py::test_one PASSED [ 50%]
PASSED test_b.py::test_two
FAILED test_c.py::test_three
"""
        result = parse_log_seaborn(log, test_spec=None)

        assert result == {
            "test_a.py::test_one": TestStatus.PASSED.value,
            "test_b.py::test_two": TestStatus.PASSED.value,
            "test_c.py::test_three": TestStatus.FAILED.value,
        }

    def test_bare_status_lines_do_not_crash(self):
        """Status words on their own line (e.g. interleaved/captured output)
        must be ignored rather than raising IndexError."""
        log = """\
test_a.py::test_one PASSED [ 50%]
PASSED
FAILED
 PASSED
test_b.py::test_two PASSED [100%]
"""
        result = parse_log_seaborn(log, test_spec=None)

        assert result == {
            "test_a.py::test_one": TestStatus.PASSED.value,
            "test_b.py::test_two": TestStatus.PASSED.value,
        }


class TestParseLogSympyDuplicateNames:
    def test_later_pass_in_another_file_does_not_hide_a_failure(self):
        log = """\
_____________ sympy/printing/pretty/tests/test_pretty.py:test_MatrixSymbol_printing _____________
test_MatrixSymbol_printing F
sympy/printing/tests/test_str.py ..F                                  [FAIL]
test_MatrixSymbol_printing ok
"""
        result = parse_log_sympy(log, test_spec=None)
        assert result["test_MatrixSymbol_printing"] == TestStatus.FAILED.value

    def test_passing_test_is_still_passed(self):
        log = "test_MatrixSymbol_printing ok\ntest_other ok\n"
        result = parse_log_sympy(log, test_spec=None)
        assert result["test_MatrixSymbol_printing"] == TestStatus.PASSED.value
