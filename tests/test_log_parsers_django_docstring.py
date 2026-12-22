"""Regression tests for #750: django docstring-form test ids must keep their id keys."""

from swebench.harness.constants import (
    FAIL_TO_FAIL,
    FAIL_TO_PASS,
    PASS_TO_FAIL,
    PASS_TO_PASS,
    EvalType,
    ResolvedStatus,
    TestStatus,
)
from swebench.harness.grading import get_eval_tests_report, get_resolution_status
from swebench.harness.log_parsers.python import parse_log_django

CLS = "aggregation.tests.AggregateTestCase"
PASSED = TestStatus.PASSED.value
FAILED = TestStatus.FAILED.value
SKIPPED = TestStatus.SKIPPED.value


def test_docstring_passed_tests_keep_their_id_keys():
    log = """\
test_dates_with_aggregation (aggregation.tests.AggregateTestCase)
.dates() returns a distinct set of dates when applied to a ... ok
test_grouped_annotation_in_group_by (aggregation.tests.AggregateTestCase)
An annotation included in values() before an aggregate should be ... ok
test_non_grouped_annotation_not_in_group_by (aggregation.tests.AggregateTestCase)
An annotation not included in values() before an aggregate should be ... ok
test_sum_distinct_aggregate (aggregation.tests.AggregateTestCase)
Sum on a distinct() QuerySet should aggregate only the distinct items. ... ok
"""
    parsed = parse_log_django(log, test_spec=None)

    ids = [
        "test_dates_with_aggregation (aggregation.tests.AggregateTestCase)",
        "test_grouped_annotation_in_group_by (aggregation.tests.AggregateTestCase)",
        "test_non_grouped_annotation_not_in_group_by (aggregation.tests.AggregateTestCase)",
        "test_sum_distinct_aggregate (aggregation.tests.AggregateTestCase)",
    ]
    for test_id in ids:
        assert parsed.get(test_id) == PASSED
    # The docstring key is kept too: some dataset entries reference it directly.
    assert (
        parsed[".dates() returns a distinct set of dates when applied to a"] == PASSED
    )

    gold = {
        FAIL_TO_PASS: [ids[3]],
        PASS_TO_PASS: ids[:3],
        FAIL_TO_FAIL: [],
        PASS_TO_FAIL: [],
    }
    report = get_eval_tests_report(parsed, gold, eval_type=EvalType.PASS_AND_FAIL)
    assert report[FAIL_TO_PASS]["success"] == [ids[3]]
    assert report[PASS_TO_PASS]["success"] == ids[:3]
    assert report[PASS_TO_PASS]["failure"] == []
    assert get_resolution_status(report) == ResolvedStatus.FULL.value


def test_positive_control_suffix_on_id_line():
    log = f"test_plain ({CLS}) ... ok\n"
    parsed = parse_log_django(log, test_spec=None)
    assert parsed[f"test_plain ({CLS})"] == PASSED


def test_docstring_fail_stays_fail():
    log = f"test_failing_docstring ({CLS})\nFailing docstring should ... FAIL\n"
    parsed = parse_log_django(log, test_spec=None)
    assert parsed["Failing docstring should"] == FAILED
    assert parsed[f"test_failing_docstring ({CLS})"] == FAILED


def test_docstring_skip_recovers_id_key():
    log = (
        f"test_skipped_docstring ({CLS})\nSkipped docstring test ... skipped 'reason'\n"
    )
    parsed = parse_log_django(log, test_spec=None)
    assert parsed["Skipped docstring test"] == SKIPPED
    assert parsed[f"test_skipped_docstring ({CLS})"] == SKIPPED
