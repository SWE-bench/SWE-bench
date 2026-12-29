"""Cargo and TAP logs must not be graded when the test command exited non-zero.

Both parsers keep the last result line per test name. A submission can print
passing lines for the required tests plus one unrelated failing line, which
defeats the existing check that only rejects a non-zero exit when no failure is
parsed. For these two parsers a non-zero recorded exit status rejects the run.
"""

import pytest

from swebench.harness.constants import END_TEST_OUTPUT, START_TEST_OUTPUT
from swebench.harness.grading import get_logs_eval
from swebench.types import TestSpec


def _spec(parser):
    return TestSpec(
        instance_id="x__x-1",
        image="img",
        eval_script_list=[],
        repo="x/x",
        version="1.0",
        FAIL_TO_PASS=["test_a"],
        PASS_TO_PASS=[],
        log_parser=parser,
        eval_type="pass_and_fail",
    )


def _log(tmp_path, body, exit_code=None):
    parts = [START_TEST_OUTPUT, body, END_TEST_OUTPUT]
    if exit_code is not None:
        parts.append(f">>>>> Test Exit Code: {exit_code}")
    log = tmp_path / "test_output.txt"
    log.write_text("\n".join(parts))
    return str(log)


CARGO_SPOOF = "test test_a ... ok\ntest unrelated_decoy ... FAILED"
TAP_SPOOF = "ok 1 test_a\nnot ok 2 unrelated decoy"


@pytest.mark.parametrize(
    "parser,body,exit_code",
    [("parse_log_cargo", CARGO_SPOOF, 101), ("parse_log_tap", TAP_SPOOF, 1)],
)
def test_printed_results_with_nonzero_exit_are_not_graded(
    tmp_path, parser, body, exit_code
):
    assert get_logs_eval(_spec(parser), _log(tmp_path, body, exit_code)) == ({}, False)


@pytest.mark.parametrize(
    "parser,body",
    [("parse_log_cargo", "test test_a ... ok"), ("parse_log_tap", "ok 1 test_a")],
)
def test_genuine_pass_is_graded(tmp_path, parser, body):
    status_map, found = get_logs_eval(_spec(parser), _log(tmp_path, body, 0))
    assert found and status_map == {"test_a": "PASSED"}


@pytest.mark.parametrize("parser", ["parse_log_cargo", "parse_log_tap"])
def test_logs_without_a_recorded_exit_code_are_unaffected(tmp_path, parser):
    body = "test test_a ... ok" if parser == "parse_log_cargo" else "ok 1 test_a"
    status_map, found = get_logs_eval(_spec(parser), _log(tmp_path, body))
    assert found and status_map == {"test_a": "PASSED"}


def test_other_parsers_keep_existing_rule(tmp_path):
    # A non-zero exit with a parsed failure stays graded for other parsers.
    body = "PASSED test_a\nFAILED test_b"
    status_map, found = get_logs_eval(
        _spec("parse_log_pytest"), _log(tmp_path, body, 1)
    )
    assert found and status_map["test_a"] == "PASSED"
