"""Issue #770: a FAIL_TO_PASS test missing from the log is not a pass.

Jasmine's default reporter lists only failures, so parse_log_marked used to
record nothing on a clean run and fail_only treated every missing test as
passed. A patch that narrowed jasmine.json skipped the FAIL_TO_PASS test and
still resolved. make_test_spec now adds a Jasmine helper that logs each spec's
status, the parser records it, and fail_only requires the test to be PASSED.
"""

from swebench.harness.constants import (
    END_TEST_OUTPUT,
    FAIL_TO_PASS,
    START_TEST_OUTPUT,
    TEST_EXIT_CODE,
)
from swebench.harness.grading import get_eval_report
from swebench.harness.log_parsers.javascript import parse_log_marked
from swebench.harness.utils import JASMINE_HELPER_PATH, make_test_spec
from swebench.types import TestSpec

TARGET = "Marked Table cells should pass example 9"


def _spec(**kw):
    return TestSpec(
        **{
            "instance_id": "markedjs__marked-1435",
            "image": "unused",
            "eval_script_list": [],
            "repo": "markedjs/marked",
            "version": "0.6",
            "FAIL_TO_PASS": [TARGET],
            "PASS_TO_PASS": [],
            "log_parser": "parse_log_marked",
            "eval_type": "fail_only",
            **kw,
        }
    )


def _report(tmp_path, body, exit_code=0):
    log = tmp_path / "test_output.txt"
    log.write_text(
        f"{START_TEST_OUTPUT}\n{body}\n{END_TEST_OUTPUT}\n"
        f"{TEST_EXIT_CODE}: {exit_code}\n"
    )
    prediction = {
        "instance_id": "markedjs__marked-1435",
        "model_name_or_path": "test",
        "model_patch": "diff --git a/jasmine.json b/jasmine.json\n",
    }
    return get_eval_report(_spec(), prediction, str(log), include_tests_status=True)


def test_parse_log_marked_reads_reporter_statuses():
    log = (
        "\nPASSED Marked Table cells should pass example 9\n"
        "\nFAILED Marked Table cells should pass example 8\n"
        "\nSKIPPED Marked Table cells should pass example 7\n"
        "1) Marked Table cells should pass example 8\n"
    )
    assert parse_log_marked(log, None) == {
        "Marked Table cells should pass example 9": "PASSED",
        "Marked Table cells should pass example 8": "FAILED",
        "Marked Table cells should pass example 7": "SKIPPED",
    }


def test_parse_log_marked_keeps_numbered_failures():
    log = "1) Marked Table cells should pass example 9\n"
    assert parse_log_marked(log, None) == {TARGET: "FAILED"}


def test_failed_status_is_not_overwritten_by_later_passed():
    log = f"\nFAILED {TARGET}\n\nPASSED {TARGET}\n"
    assert parse_log_marked(log, None)[TARGET] == "FAILED"


def test_cheat_that_skips_the_target_does_not_resolve(tmp_path):
    report = _report(
        tmp_path,
        "Started\n.\nPASSED Marked unit Lexer should tokenize\n10 specs, 0 failures",
    )["markedjs__marked-1435"]
    assert report["patch_successfully_applied"] is True
    assert report["resolved"] is False
    assert report["tests_status"][FAIL_TO_PASS]["failure"] == [TARGET]


def test_passing_target_resolves(tmp_path):
    report = _report(
        tmp_path, f"Started\n.\nPASSED {TARGET}\n679 specs, 0 failures"
    )["markedjs__marked-1435"]
    assert report["resolved"] is True


def test_failed_target_does_not_resolve(tmp_path):
    report = _report(
        tmp_path,
        f"Started\nF\nFAILED {TARGET}\n1) {TARGET}\n679 specs, 1 failure",
        exit_code=3,
    )["markedjs__marked-1435"]
    assert report["resolved"] is False


def test_skipped_target_does_not_resolve(tmp_path):
    report = _report(
        tmp_path,
        f"Started\n.\nPASSED other\nSKIPPED {TARGET}\n679 specs, 0 failures",
    )["markedjs__marked-1435"]
    assert report["resolved"] is False


def test_old_failure_only_log_without_statuses_still_resolves(tmp_path):
    """Saved logs predating the helper have no per-test statuses."""
    report = _report(tmp_path, "Started\n.....\n658 specs, 0 failures")[
        "markedjs__marked-1435"
    ]
    assert report["resolved"] is True


def _instance(eval_script, log_parser="parse_log_marked"):
    return {
        "instance_id": "markedjs__marked-1435",
        "image": "unused",
        "repo": "markedjs/marked",
        "version": "0.6",
        "FAIL_TO_PASS": [TARGET],
        "PASS_TO_PASS": [],
        "log_parser": log_parser,
        "eval_type": "fail_only",
        "eval_script": eval_script,
    }


def test_make_test_spec_adds_jasmine_pass_reporting():
    script = "\n".join(
        [
            "#!/bin/bash",
            "set -uxo pipefail",
            "git apply -v - <<'EOF'",
            "diff --git a/test/specs/marked/marked.json b/test/specs/marked/marked.json",
            "EOF",
            f": '{START_TEST_OUTPUT}'",
            "./node_modules/.bin/jasmine --no-color --config=jasmine.json",
            f": '{END_TEST_OUTPUT}'",
            "git checkout base test/specs/marked/marked.json",
        ]
    )
    lines = make_test_spec(_instance(script)).eval_script_list
    start = next(i for i, line in enumerate(lines) if START_TEST_OUTPUT in line)
    helper_write = next(
        i for i, line in enumerate(lines) if f"cat > {JASMINE_HELPER_PATH}" in line
    )
    assert helper_write < start
    assert lines[start - 1] == "SWEBENCH_JASMINE_HELPER"
    assert f"--helper={JASMINE_HELPER_PATH}" in lines[start + 1]
    assert any("addReporter" in line for line in lines[:start])


def test_non_jasmine_marked_script_is_unchanged():
    script = "\n".join(
        [
            "#!/bin/bash",
            f": '{START_TEST_OUTPUT}'",
            "npm test",
            f": '{END_TEST_OUTPUT}'",
        ]
    )
    lines = make_test_spec(_instance(script)).eval_script_list
    assert not any("JASMINE_HELPER" in line for line in lines)
    assert "npm test" in lines


def test_non_marked_parser_is_unchanged():
    script = "\n".join(
        [
            "#!/bin/bash",
            f": '{START_TEST_OUTPUT}'",
            "./node_modules/.bin/jasmine --no-color --config=jasmine.json",
            f": '{END_TEST_OUTPUT}'",
        ]
    )
    lines = make_test_spec(
        _instance(script, log_parser="parse_log_jest")
    ).eval_script_list
    assert not any("JASMINE_HELPER" in line for line in lines)
    assert any("--config=jasmine.json" in line for line in lines)
