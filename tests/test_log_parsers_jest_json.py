from swebench.harness.constants import FAIL_TO_PASS, PASS_TO_PASS
from swebench.harness.constants import TestStatus as Status
from swebench.harness.grading import get_eval_tests_report
from swebench.harness.log_parsers.javascript import parse_log_jest_json


def test_transformed_jest_json_keeps_skipped_assertions():
    log = """[PASSED] Map > updates a key
[FAILED] Map > compares sizes
[PENDING] Map > iterates old entries
[TODO] OrderedMap > iterates old entries
"""
    assert parse_log_jest_json(log, test_spec=None) == {
        "Map > updates a key": Status.PASSED.value,
        "Map > compares sizes": Status.FAILED.value,
        "Map > iterates old entries": Status.SKIPPED.value,
        "OrderedMap > iterates old entries": Status.SKIPPED.value,
    }


def test_jest_skip_maintains_a_test_but_does_not_resolve_it():
    statuses = parse_log_jest_json(
        "[PENDING] Map > updates\n[PENDING] Map > iterates", test_spec=None
    )
    report = get_eval_tests_report(
        statuses,
        {FAIL_TO_PASS: ["Map > updates"], PASS_TO_PASS: ["Map > iterates"]},
    )
    assert report[FAIL_TO_PASS]["failure"] == ["Map > updates"]
    assert report[PASS_TO_PASS]["success"] == ["Map > iterates"]
