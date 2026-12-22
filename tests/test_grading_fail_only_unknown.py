"""Fail-only grading must account for failures not listed in the gold results (#701).

Chart.js, marked, p5.js, bpmn-js, openlayers, and eslint use fail-only log
parsers that usually emit only failing tests (and sometimes passing tests).
When an instance has an empty PASS_TO_PASS list, a regression in any other
test in the suite used to disappear: only gold F2P and P2P names were checked,
so the instance scored RESOLVED_FULL despite a real failure in the log.
"""

from swebench.harness.constants import (
    END_TEST_OUTPUT,
    FAIL_TO_FAIL,
    FAIL_TO_PASS,
    PASS_TO_FAIL,
    PASS_TO_PASS,
    START_TEST_OUTPUT,
    EvalType,
    ResolvedStatus,
    TestStatus,
)
from swebench.harness.grading import (
    get_eval_report,
    get_eval_tests_report,
    get_resolution_status,
)
from swebench.types import TestSpec

PASSED = TestStatus.PASSED.value
FAILED = TestStatus.FAILED.value


def _gold(f2p, p2p):
    return {FAIL_TO_PASS: f2p, PASS_TO_PASS: p2p}


def test_unknown_failure_blocks_resolution_when_p2p_is_empty():
    """Regression: an unlisted failing sibling was ignored and scored FULL."""
    report = get_eval_tests_report(
        {"regression test": FAILED},
        _gold(["target test"], []),
        eval_type=EvalType.FAIL_ONLY,
    )
    assert report[FAIL_TO_PASS]["success"] == ["target test"]
    assert report[PASS_TO_PASS]["success"] == []
    assert report[PASS_TO_PASS]["failure"] == ["regression test"]
    assert get_resolution_status(report) == ResolvedStatus.NO.value


def test_known_p2p_is_not_duplicated_and_unknown_passes_are_ignored():
    status_map = {
        "target test": PASSED,
        "known p2p": PASSED,
        "unlisted passing test": PASSED,
    }
    report = get_eval_tests_report(
        status_map,
        _gold(["target test"], ["known p2p"]),
        eval_type=EvalType.FAIL_ONLY,
    )
    assert report[PASS_TO_PASS]["success"] == ["known p2p"]
    assert report[PASS_TO_PASS]["failure"] == []
    assert get_resolution_status(report) == ResolvedStatus.FULL.value


def test_known_and_unknown_failures_are_both_reported():
    status_map = {"known p2p": FAILED, "unlisted failure": FAILED}
    report = get_eval_tests_report(
        status_map,
        _gold(["target test"], ["known p2p"]),
        eval_type=EvalType.FAIL_ONLY,
    )
    assert report[PASS_TO_PASS]["failure"] == ["known p2p", "unlisted failure"]
    assert get_resolution_status(report) == ResolvedStatus.NO.value


def test_pass_and_fail_mode_still_ignores_unlisted_tests():
    """PASS_AND_FAIL grading explicitly evaluates only the listed gold cases."""
    report = get_eval_tests_report(
        {"target test": PASSED, "unlisted failure": FAILED},
        _gold(["target test"], []),
        eval_type=EvalType.PASS_AND_FAIL,
    )
    assert report[PASS_TO_PASS]["failure"] == []
    assert get_resolution_status(report) == ResolvedStatus.FULL.value


def test_chartjs_fail_only_log_does_not_resolve_with_unlisted_failure(tmp_path):
    log = (
        f"{START_TEST_OUTPUT}\n"
        "Chrome 120.0.0 (Linux x86_64) regression test FAILED\n"
        "Executed 2 of 2 (skipped 0) FAILED\n"
        "TOTAL: 1 FAILED, 1 SUCCESS\n"
        f"{END_TEST_OUTPUT}\n"
        ">>>>> Test Exit Code: 1\n"
    )
    path = tmp_path / "test_output.txt"
    path.write_text(log)
    spec = TestSpec(
        instance_id="chartjs__Chart.js-701",
        image="x:latest",
        eval_script_list=[],
        repo="chartjs/Chart.js",
        version="1.0",
        FAIL_TO_PASS=["target test"],
        PASS_TO_PASS=[],
        log_parser="parse_log_chart_js",
        eval_type="fail_only",
    )
    prediction = {
        "instance_id": spec.instance_id,
        "model_name_or_path": "repro",
        "model_patch": "diff --git a/README.md b/README.md\n",
    }
    report = get_eval_report(spec, prediction, str(path), include_tests_status=True)
    result = report[spec.instance_id]
    assert result["resolved"] is False
    assert result["tests_status"][FAIL_TO_PASS]["success"] == ["target test"]
    # parse_log_chart_js keeps the whitespace before "FAILED", as real Chart.js ids do.
    assert result["tests_status"][PASS_TO_PASS]["failure"] == ["regression test "]


def test_fail_to_fail_is_not_reported_as_p2p_regression_when_calculate_to_fail():
    report = get_eval_tests_report(
        {"target": PASSED, "legacy": FAILED},
        {
            FAIL_TO_PASS: ["target"],
            PASS_TO_PASS: [],
            FAIL_TO_FAIL: ["legacy"],
            PASS_TO_FAIL: [],
        },
        calculate_to_fail=True,
        eval_type=EvalType.FAIL_ONLY,
    )
    assert report[PASS_TO_PASS]["failure"] == []
    assert report[FAIL_TO_FAIL]["failure"] == ["legacy"]
    assert get_resolution_status(report) == ResolvedStatus.FULL.value


def test_pass_to_fail_is_not_reported_as_p2p_regression_when_calculate_to_fail():
    report = get_eval_tests_report(
        {"target": PASSED, "expected_failure": FAILED},
        {
            FAIL_TO_PASS: ["target"],
            PASS_TO_PASS: [],
            FAIL_TO_FAIL: [],
            PASS_TO_FAIL: ["expected_failure"],
        },
        calculate_to_fail=True,
        eval_type=EvalType.FAIL_ONLY,
    )
    assert report[PASS_TO_PASS]["failure"] == []
    assert report[PASS_TO_FAIL]["failure"] == ["expected_failure"]
    assert get_resolution_status(report) == ResolvedStatus.FULL.value


def test_unknown_failure_still_blocks_with_calculate_to_fail_enabled():
    report = get_eval_tests_report(
        {"target": PASSED, "legacy": FAILED, "other": FAILED},
        {
            FAIL_TO_PASS: ["target"],
            PASS_TO_PASS: [],
            FAIL_TO_FAIL: ["legacy"],
            PASS_TO_FAIL: [],
        },
        calculate_to_fail=True,
        eval_type=EvalType.FAIL_ONLY,
    )
    assert report[PASS_TO_PASS]["failure"] == ["other"]
    assert report[FAIL_TO_FAIL]["failure"] == ["legacy"]
    assert get_resolution_status(report) == ResolvedStatus.NO.value
