from itertools import permutations

import pytest

from swebench.harness.constants import (
    FAIL_TO_FAIL,
    FAIL_TO_PASS,
    PASS_TO_FAIL,
    PASS_TO_PASS,
    ResolvedStatus,
)
from swebench.harness.constants import TestStatus as Status
from swebench.harness.grading import get_eval_tests_report, get_resolution_status
from swebench.harness.log_parsers.go import parse_log_gotest


def test_same_name_in_two_packages_does_not_hide_failure():
    log = """=== RUN   TestParse
--- FAIL: TestParse (0.00s)
FAIL
FAIL    example.org/parser    0.003s
=== RUN   TestParse
--- PASS: TestParse (0.00s)
PASS
ok      example.org/format    0.004s
"""
    statuses = parse_log_gotest(log, None)
    report = get_eval_tests_report(
        statuses,
        {
            FAIL_TO_PASS: ["TestParse"],
            PASS_TO_PASS: [],
            FAIL_TO_FAIL: [],
            PASS_TO_FAIL: [],
        },
    )
    assert report[FAIL_TO_PASS]["failure"] == ["TestParse"]
    assert get_resolution_status(report) == ResolvedStatus.NO.value


@pytest.mark.parametrize("order", list(permutations(["FAIL", "SKIP", "PASS"])))
def test_repeated_subtest_failure_is_independent_of_order(order):
    log = "\n".join(f"    --- {status}: TestAPI/empty (0.01s)" for status in order)
    assert parse_log_gotest(log, None) == {"TestAPI/empty": Status.FAILED.value}


def test_pass_in_another_run_does_not_turn_a_skip_into_a_pass():
    log = """--- SKIP: TestOptional (0.00s)
--- PASS: TestOptional (0.00s)
--- PASS: TestAlways (0.00s)
--- PASS: TestAlways (0.01s)
"""
    assert parse_log_gotest(log, None) == {
        "TestOptional": Status.SKIPPED.value,
        "TestAlways": Status.PASSED.value,
    }
