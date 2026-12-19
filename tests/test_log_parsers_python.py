import pytest

from swebench.harness.constants import TestStatus
from swebench.harness.log_parsers.python import parse_log_seaborn, parse_log_sympy


class TestParseLogSympy:
    @pytest.mark.parametrize(
        "marker, status", [("F", TestStatus.FAILED), ("E", TestStatus.ERROR)]
    )
    def test_later_pass_does_not_hide_a_failure_in_another_file(self, marker, status):
        log = f"""\
sympy/printing/tests/test_pretty.py[2]
test_MatrixSymbol_printing {marker}
test_other ok     [FAIL]
sympy/printing/tests/test_str.py[2]
test_MatrixSymbol_printing ok
test_other ok     [OK]
"""
        result = parse_log_sympy(log, test_spec=None)
        assert result["test_MatrixSymbol_printing"] == status.value

    @pytest.mark.parametrize("separator", [":", "::"])
    def test_failure_summary_also_applies_to_the_bare_name(self, separator):
        qualified = f"sympy/printing/tests/test_str.py{separator}test_shared"
        log = f"test_shared ok\ntest_unrelated ok\n________ {qualified} ________\n"
        result = parse_log_sympy(log, test_spec=None)
        assert result[qualified] == TestStatus.FAILED.value
        assert result["test_shared"] == TestStatus.FAILED.value
        assert result["test_unrelated"] == TestStatus.PASSED.value

    def test_printed_location_is_not_a_failure_summary(self):
        log = (
            "see test_str.py:test_shared for details\ntest_shared ok\ntest_shared ok\n"
        )
        result = parse_log_sympy(log, test_spec=None)
        assert result["test_shared"] == TestStatus.PASSED.value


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
