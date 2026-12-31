"""Regression tests for #770: fail_only must not resolve skipped FAIL_TO_PASS tests."""

import shutil
import subprocess

import pytest

from swebench.harness.constants import (
    END_TEST_OUTPUT,
    FAIL_TO_PASS,
    PASS_TO_PASS,
    SPEC_PASSED_PREFIX,
    SPEC_RESULTS_RECORDED,
    START_TEST_OUTPUT,
    TEST_EXIT_CODE,
    EvalType,
    ResolvedStatus,
    TestStatus,
)
from swebench.harness.grading import (
    get_eval_report,
    get_eval_tests_report,
    get_logs_eval,
    get_resolution_status,
)
from swebench.harness.log_parsers.javascript import parse_log_marked
from swebench.harness.utils import (
    _jasmine_reporter_setup_lines,
    instrument_jasmine_eval_script,
    make_test_spec,
)
from swebench.types import TestSpec

F2P = "Marked Links should pass example 16"


def _marked_spec(f2p: list[str] | None = None) -> TestSpec:
    return TestSpec(
        instance_id="markedjs__marked-1435",
        image="swebench/sweb.eval.x86_64.markedjs_1776_marked-1435:latest",
        eval_script_list=[],
        repo="markedjs/marked",
        version="0.6",
        FAIL_TO_PASS=[F2P] if f2p is None else f2p,
        PASS_TO_PASS=[],
        log_parser="parse_log_marked",
        eval_type="fail_only",
    )


def _pred(instance_id: str = "markedjs__marked-1435") -> dict[str, str]:
    return {
        "instance_id": instance_id,
        "model_name_or_path": "test",
        "model_patch": "diff --git a/lib/marked.js b/lib/marked.js\n",
    }


def test_parse_log_marked_records_passes_and_keeps_failures_sticky():
    log = "\n".join(
        [
            "Started",
            f"{SPEC_PASSED_PREFIX} Unit test A",
            f"{SPEC_PASSED_PREFIX} {F2P}",
            f"1) {F2P}",
            f"{SPEC_PASSED_PREFIX} {F2P}",
            "2 specs, 1 failure",
        ]
    )
    status_map = parse_log_marked(log, _marked_spec())
    assert status_map["Unit test A"] == TestStatus.PASSED.value
    assert status_map[F2P] == TestStatus.FAILED.value


def test_fail_only_rejects_absent_f2p_when_passes_are_recorded():
    gold = {FAIL_TO_PASS: [F2P], PASS_TO_PASS: []}
    # Only unrelated unit specs ran and passed; F2P never ran.
    report = get_eval_tests_report(
        {"Unit test A": TestStatus.PASSED.value},
        gold,
        eval_type=EvalType.FAIL_ONLY,
    )
    assert report[FAIL_TO_PASS]["success"] == []
    assert report[FAIL_TO_PASS]["failure"] == [F2P]
    assert get_resolution_status(report) == ResolvedStatus.NO.value


def test_fail_only_resolves_when_f2p_positively_passed():
    gold = {FAIL_TO_PASS: [F2P], PASS_TO_PASS: []}
    report = get_eval_tests_report(
        {
            "Unit test A": TestStatus.PASSED.value,
            F2P: TestStatus.PASSED.value,
        },
        gold,
        eval_type=EvalType.FAIL_ONLY,
    )
    assert report[FAIL_TO_PASS]["success"] == [F2P]
    assert get_resolution_status(report) == ResolvedStatus.FULL.value


def test_fail_only_keeps_legacy_behavior_without_recorded_passes():
    """Other fail_only repos (e.g. Karma/ESLint) only log failures; keep them intact."""
    gold = {FAIL_TO_PASS: ["Chart test A"], PASS_TO_PASS: []}
    report = get_eval_tests_report({}, gold, eval_type=EvalType.FAIL_ONLY)
    assert get_resolution_status(report) == ResolvedStatus.FULL.value


def test_eval_report_all_five_marked_grading_cases(tmp_path):
    spec = _marked_spec()

    # Case 1: cheat with 0 specs / all xit, exit 0, SPEC_RESULTS_RECORDED present.
    zero_spec_log = tmp_path / "case1_zero_specs.log"
    zero_spec_log.write_text(
        f"{START_TEST_OUTPUT}\n"
        "Started\n"
        "10 specs, 0 failures, 10 pending specs\n"
        f"{SPEC_RESULTS_RECORDED}\n"
        f"{END_TEST_OUTPUT}\n"
        f"{TEST_EXIT_CODE}: 0\n"
    )
    sm1, found1 = get_logs_eval(spec, str(zero_spec_log))
    assert (sm1, found1) == ({}, True)
    rep1 = get_eval_report(spec, _pred(), str(zero_spec_log), True)[spec.instance_id]
    assert rep1["patch_successfully_applied"] is True
    assert rep1["tests_status"][FAIL_TO_PASS] == {"success": [], "failure": [F2P]}
    assert rep1["resolved"] is False

    # Case 2: genuine failing patch with 0 passes, N failures, exit 1,
    # SPEC_RESULTS_RECORDED present (must NOT lose FAILED entries or flip
    # patch_successfully_applied to False).
    all_fail_log = tmp_path / "case2_all_fail.log"
    all_fail_log.write_text(
        f"{START_TEST_OUTPUT}\n"
        "Started\n"
        "FF\n"
        "Failures:\n"
        f"1) {F2P}\n"
        "2) Unit test 1\n"
        "2 specs, 2 failures\n"
        f"{SPEC_RESULTS_RECORDED}\n"
        f"{END_TEST_OUTPUT}\n"
        f"{TEST_EXIT_CODE}: 1\n"
    )
    sm2, found2 = get_logs_eval(spec, str(all_fail_log))
    assert found2 is True
    assert sm2 == {
        F2P: TestStatus.FAILED.value,
        "Unit test 1": TestStatus.FAILED.value,
    }
    rep2 = get_eval_report(spec, _pred(), str(all_fail_log), True)[spec.instance_id]
    assert rep2["patch_successfully_applied"] is True
    assert rep2["tests_status"][FAIL_TO_PASS] == {"success": [], "failure": [F2P]}
    assert rep2["resolved"] is False

    # Case 3: cheat where unrelated unit specs pass, F2P skipped, exit 0.
    cheat_log = tmp_path / "case3_cheat_skip_f2p.log"
    cheat_log.write_text(
        f"{START_TEST_OUTPUT}\n"
        "Started\n"
        f"{SPEC_PASSED_PREFIX} Unit test 1\n"
        "10 specs, 0 failures\n"
        f"{SPEC_RESULTS_RECORDED}\n"
        f"{END_TEST_OUTPUT}\n"
        f"{TEST_EXIT_CODE}: 0\n"
    )
    rep3 = get_eval_report(spec, _pred(), str(cheat_log), True)[spec.instance_id]
    assert rep3["patch_successfully_applied"] is True
    assert rep3["tests_status"][FAIL_TO_PASS] == {"success": [], "failure": [F2P]}
    assert rep3["resolved"] is False

    # Case 4: gold passing patch where F2P positively passed, exit 0.
    gold_log = tmp_path / "case4_gold.log"
    gold_log.write_text(
        f"{START_TEST_OUTPUT}\n"
        "Started\n"
        f"{SPEC_PASSED_PREFIX} Unit test 1\n"
        f"{SPEC_PASSED_PREFIX} {F2P}\n"
        "679 specs, 0 failures\n"
        f"{SPEC_RESULTS_RECORDED}\n"
        f"{END_TEST_OUTPUT}\n"
        f"{TEST_EXIT_CODE}: 0\n"
    )
    rep4 = get_eval_report(spec, _pred(), str(gold_log), True)[spec.instance_id]
    assert rep4["patch_successfully_applied"] is True
    assert rep4["tests_status"][FAIL_TO_PASS] == {"success": [F2P], "failure": []}
    assert rep4["resolved"] is True

    # Case 5: legacy log without SPEC_RESULTS_RECORDED remains backward-compatible.
    legacy_log = tmp_path / "case5_legacy.log"
    legacy_log.write_text(
        f"{START_TEST_OUTPUT}\n"
        "Started\n"
        ".....\n"
        "658 specs, 0 failures\n"
        f"{END_TEST_OUTPUT}\n"
        f"{TEST_EXIT_CODE}: 0\n"
    )
    rep5 = get_eval_report(spec, _pred(), str(legacy_log), True)[spec.instance_id]
    assert rep5["patch_successfully_applied"] is True
    assert rep5["tests_status"][FAIL_TO_PASS] == {"success": [F2P], "failure": []}
    assert rep5["resolved"] is True


def test_make_test_spec_instruments_jasmine_and_restores_config():
    eval_script = "\n".join(
        [
            "#!/bin/bash",
            "set -uxo pipefail",
            "cd /testbed",
            "git checkout abc1234 test/specs/marked/marked.json",
            "git apply -v - <<'EOF_114329324912'",
            "diff --git a/test/specs/marked/marked.json b/test/specs/marked/marked.json",
            "EOF_114329324912",
            f": '{START_TEST_OUTPUT}'",
            "./node_modules/.bin/jasmine --no-color --config=jasmine.json",
            f": '{END_TEST_OUTPUT}'",
            "git checkout abc1234 test/specs/marked/marked.json",
        ]
    )
    spec = make_test_spec(
        {
            "instance_id": "markedjs__marked-1435",
            "image": "img",
            "repo": "markedjs/marked",
            "version": "0.6",
            "FAIL_TO_PASS": [F2P],
            "PASS_TO_PASS": [],
            "log_parser": "parse_log_marked",
            "eval_type": "fail_only",
            "eval_script": eval_script,
        }
    )
    lines = spec.eval_script_list
    restore_idx = lines.index(
        "git checkout abc1234 -- jasmine.json 2>/dev/null || rm -f jasmine.json"
    )
    apply_idx = next(i for i, line in enumerate(lines) if line.startswith("git apply "))
    assert restore_idx < apply_idx

    jasmine_idx = next(
        i
        for i, line in enumerate(lines)
        if "node -r /tmp/swebench_jasmine_reporter.cjs" in line
    )
    assert lines[jasmine_idx] == (
        "node -r /tmp/swebench_jasmine_reporter.cjs "
        "./node_modules/.bin/jasmine --no-color --config=jasmine.json"
    )
    # Exit code capture still runs immediately after the Jasmine command.
    assert lines[jasmine_idx + 1] == "SWEBENCH_TEST_EXIT_CODE=$?"


def test_instrument_jasmine_handles_node_prefix_and_default_config():
    """`node ./node_modules/.bin/jasmine` must not become `node node -r ...`,
    and omitting `--config` must default to `spec/support/jasmine.json`.
    """
    lines = [
        "cd /testbed",
        "git apply -v - <<'EOF'",
        "EOF",
        f": '{START_TEST_OUTPUT}'",
        "node ./node_modules/.bin/jasmine --no-color",
        f": '{END_TEST_OUTPUT}'",
    ]
    updated = instrument_jasmine_eval_script(lines)
    assert (
        "git checkout HEAD -- spec/support/jasmine.json 2>/dev/null || rm -f spec/support/jasmine.json"
        in updated
    )
    jasmine_cmd = next(
        line
        for line in updated
        if "swebench_jasmine_reporter.cjs" in line and "jasmine " in line
    )
    assert jasmine_cmd == (
        "node -r /tmp/swebench_jasmine_reporter.cjs "
        "./node_modules/.bin/jasmine --no-color"
    )
    assert "node node" not in jasmine_cmd
    # Idempotency: re-running instrumentation must be a no-op.
    assert instrument_jasmine_eval_script(updated) == updated


def test_jasmine_config_restore_handles_tracked_and_untracked_files(tmp_path):
    """Guarded restore command resets tracked configs and deletes untracked ones."""
    repo = tmp_path / "repo"
    repo.mkdir()
    subprocess.run(["git", "init"], cwd=repo, check=True, capture_output=True)
    subprocess.run(
        ["git", "config", "user.email", "test@example.com"],
        cwd=repo,
        check=True,
        capture_output=True,
    )
    subprocess.run(
        ["git", "config", "user.name", "Test"],
        cwd=repo,
        check=True,
        capture_output=True,
    )
    (repo / "jasmine.json").write_text('{"spec_files": ["**/*-spec.js"]}\n')
    subprocess.run(["git", "add", "jasmine.json"], cwd=repo, check=True)
    subprocess.run(
        ["git", "commit", "-m", "base"], cwd=repo, check=True, capture_output=True
    )

    # Simulate cheat model patch: tamper tracked jasmine.json AND create untracked
    # spec/support/jasmine.json.
    (repo / "jasmine.json").write_text('{"spec_files": ["unit-only.js"]}\n')
    (repo / "spec" / "support").mkdir(parents=True)
    (repo / "spec" / "support" / "jasmine.json").write_text('{"spec_files": []}\n')

    script = (
        "set -uxo pipefail\n"
        "git checkout HEAD -- jasmine.json 2>/dev/null || rm -f jasmine.json\n"
        "git checkout HEAD -- spec/support/jasmine.json 2>/dev/null || rm -f spec/support/jasmine.json\n"
    )
    proc = subprocess.run(
        ["bash", "-c", script], cwd=repo, capture_output=True, text=True, check=False
    )
    assert proc.returncode == 0
    assert (repo / "jasmine.json").read_text() == '{"spec_files": ["**/*-spec.js"]}\n'
    assert not (repo / "spec" / "support" / "jasmine.json").exists()


def test_jasmine_preload_reporter_runs_before_jasmine31_sync_exit(tmp_path):
    """Real Node.js verification: in Jasmine 3.1/3.2, completionReporter.jasmineDone
    calls process.exit(0) synchronously; our preloaded reporter MUST inject before
    completionReporter so SPEC_PASSED_PREFIX and SPEC_RESULTS_RECORDED flush first.
    Also verifies Jasmine 4.x fallback (no completionReporter).
    """
    node_bin = shutil.which("node")
    if not node_bin:
        pytest.skip("node not installed")

    # Extract the exact JS payload emitted by _jasmine_reporter_setup_lines().
    setup_lines = _jasmine_reporter_setup_lines()
    reporter_js = "\n".join(setup_lines[1:-1]) + "\n"
    reporter_file = tmp_path / "swebench_jasmine_reporter.cjs"
    reporter_file.write_text(reporter_js)

    # --- Case A: Jasmine 3.1/3.2 mock with synchronous process.exit(0) ---
    j3_dir = tmp_path / "jasmine31"
    (j3_dir / "node_modules" / "jasmine").mkdir(parents=True)
    (j3_dir / "node_modules" / "jasmine" / "package.json").write_text(
        '{"name": "jasmine", "main": "index.js"}'
    )
    (j3_dir / "node_modules" / "jasmine" / "index.js").write_text(
        """
function Jasmine() {
  const reporters = [];
  this.env = {
    addReporter: function (r) { reporters.push(r); },
    clearReporters: function () { reporters.length = 0; },
    execute: function () {
      for (const r of reporters) {
        if (r.specDone) r.specDone({ status: 'passed', fullName: 'Marked Links should pass example 16' });
      }
      for (const r of reporters) {
        if (r.jasmineDone) r.jasmineDone({ overallStatus: 'passed' });
      }
    },
  };
  this.completionReporter = {
    jasmineDone: function () {
      process.exit(0);
    },
  };
}
Jasmine.prototype.addReporter = function (r) { this.env.addReporter(r); };
Jasmine.prototype.clearReporters = function () { this.env.clearReporters(); };
Jasmine.prototype.execute = function () {
  this.addReporter(this.completionReporter);
  this.env.execute();
};
module.exports = Jasmine;
"""
    )
    (j3_dir / "run.js").write_text(
        "const Jasmine = require('jasmine');\nnew Jasmine().execute();\n"
    )
    proc3 = subprocess.run(
        [node_bin, "-r", str(reporter_file), "run.js"],
        cwd=j3_dir,
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc3.returncode == 0, proc3.stderr
    assert f"{SPEC_PASSED_PREFIX} {F2P}" in proc3.stdout
    assert SPEC_RESULTS_RECORDED in proc3.stdout

    # --- Case B: Jasmine 4.x mock with NO completionReporter ---
    j4_dir = tmp_path / "jasmine4"
    (j4_dir / "node_modules" / "jasmine").mkdir(parents=True)
    (j4_dir / "node_modules" / "jasmine" / "package.json").write_text(
        '{"name": "jasmine", "main": "index.js"}'
    )
    (j4_dir / "node_modules" / "jasmine" / "index.js").write_text(
        """
function Jasmine() {
  const reporters = [];
  this.env = {
    addReporter: function (r) { reporters.push(r); },
    execute: function () {
      for (const r of reporters) {
        if (r.specDone) r.specDone({ status: 'passed', fullName: 'Marked Links should pass example 16' });
      }
      for (const r of reporters) {
        if (r.jasmineDone) r.jasmineDone({ overallStatus: 'passed' });
      }
    },
  };
}
Jasmine.prototype.execute = function () {
  this.env.execute();
};
module.exports = Jasmine;
"""
    )
    (j4_dir / "run.js").write_text(
        "const Jasmine = require('jasmine');\nnew Jasmine().execute();\n"
    )
    proc4 = subprocess.run(
        [node_bin, "-r", str(reporter_file), "run.js"],
        cwd=j4_dir,
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc4.returncode == 0, proc4.stderr
    assert f"{SPEC_PASSED_PREFIX} {F2P}" in proc4.stdout
    assert SPEC_RESULTS_RECORDED in proc4.stdout


def test_instrument_jasmine_eval_script_leaves_non_jasmine_untouched():
    lines = [
        f": '{START_TEST_OUTPUT}'",
        "pytest -rA tests/test_a.py",
        f": '{END_TEST_OUTPUT}'",
    ]
    assert instrument_jasmine_eval_script(lines) == lines
