"""Regression tests for parse_log_prismjs, parse_log_carbon, and parse_log_react_pdf."""

import json

import pytest

from swebench.harness.constants import (
    END_TEST_OUTPUT,
    FAIL_TO_PASS,
    PASS_TO_PASS,
    START_TEST_OUTPUT,
    EvalType,
    ResolvedStatus,
    TestStatus,
)
from swebench.harness.grading import (
    get_eval_tests_report,
    get_logs_eval,
    get_resolution_status,
)
from swebench.harness.log_parsers.javascript import (
    parse_log_carbon,
    parse_log_prismjs,
    parse_log_react_pdf,
)
from swebench.types import TestSpec

PRISM_CMD = "./node_modules/.bin/mocha tests/run.js --reporter json"


def _prism_spec() -> TestSpec:
    return TestSpec(
        instance_id="PrismJS__prism-1",
        image="prism:latest",
        eval_script_list=[],
        repo="PrismJS/prism",
        version="1.0",
        FAIL_TO_PASS=["Testing language 'js'"],
        PASS_TO_PASS=["Testing language 'css'"],
        log_parser="parse_log_prismjs",
        eval_type="pass_and_fail",
    )


class TestParseLogPrismJS:
    def test_parse_passes_failures_and_pending(self):
        payload = json.dumps(
            {
                "passes": [{"fullTitle": "Testing language 'js'"}],
                "failures": [{"fullTitle": "Testing language 'python'"}],
                "pending": [{"fullTitle": "Testing language 'css'"}],
            }
        )
        log = f"+ {PRISM_CMD}\n{payload}\n"
        result = parse_log_prismjs(log, test_spec=None)

        assert result == {
            "Testing language 'js'": TestStatus.PASSED.value,
            "Testing language 'python'": TestStatus.FAILED.value,
            "Testing language 'css'": TestStatus.SKIPPED.value,
        }

    def test_crashed_run_without_json_returns_empty(self):
        log = (
            f"+ {PRISM_CMD}\n"
            "SyntaxError: Unexpected token '}'\n"
            "    at Object.compileFunction (node:vm:360:18)\n"
        )
        assert parse_log_prismjs(log, test_spec=None) == {}

    def test_leading_braces_before_mocha_json(self):
        payload = json.dumps(
            {
                "passes": [{"fullTitle": "Testing language 'js'"}],
                "failures": [],
                "pending": [],
            }
        )
        log = (
            f"+ {PRISM_CMD}\n"
            "debug: { invalid: 1 }\n"
            '{"warning": "unrelated json"}\n'
            f"{payload}\n"
        )
        assert parse_log_prismjs(log, test_spec=None) == {
            "Testing language 'js'": TestStatus.PASSED.value
        }

    def test_trailing_braces_after_mocha_json(self):
        payload = json.dumps(
            {
                "passes": [{"fullTitle": "Testing language 'js'"}],
                "failures": [{"fullTitle": "Testing language 'c'"}],
            }
        )
        log = f"+ {PRISM_CMD}\n{payload}\nWarning: stray closing brace }}\n"
        assert parse_log_prismjs(log, test_spec=None) == {
            "Testing language 'js'": TestStatus.PASSED.value,
            "Testing language 'c'": TestStatus.FAILED.value,
        }

    def test_multiple_invocations_with_one_crash(self):
        payload = json.dumps(
            {
                "passes": [{"fullTitle": "Testing language 'js'"}],
                "failures": [],
            }
        )
        log = f"+ {PRISM_CMD}\nReferenceError: broken }}\n+ {PRISM_CMD}\n{payload}\n"
        assert parse_log_prismjs(log, test_spec=None) == {
            "Testing language 'js'": TestStatus.PASSED.value
        }

    def test_get_logs_eval_crashed_prismjs_does_not_raise(self, tmp_path):
        log_file = tmp_path / "test_output.txt"
        log_file.write_text(
            f"{START_TEST_OUTPUT}\n"
            f"+ {PRISM_CMD}\n"
            "SyntaxError: Unexpected token '}'\n"
            f"{END_TEST_OUTPUT}\n"
        )
        assert get_logs_eval(_prism_spec(), str(log_file)) == ({}, False)

    def test_pending_p2p_test_is_maintained_in_grading(self):
        payload = json.dumps(
            {
                "passes": [{"fullTitle": "Testing language 'js'"}],
                "failures": [],
                "pending": [{"fullTitle": "Testing language 'css'"}],
            }
        )
        status_map = parse_log_prismjs(f"+ {PRISM_CMD}\n{payload}\n", test_spec=None)
        gold = {
            FAIL_TO_PASS: ["Testing language 'js'"],
            PASS_TO_PASS: ["Testing language 'css'"],
        }
        report = get_eval_tests_report(
            status_map, gold, eval_type=EvalType.PASS_AND_FAIL
        )
        assert get_resolution_status(report) == ResolvedStatus.FULL.value


class TestParseLogCarbonAndReactPdf:
    @pytest.mark.parametrize("parser", [parse_log_carbon, parse_log_react_pdf])
    def test_strips_millisecond_duration_with_space(self, parser):
        log = (
            "PASS packages/react/src/Button-test.js (845 ms)\n"
            "FAIL packages/layout/tests/index.test.js (912 ms)\n"
        )
        assert parser(log, test_spec=None) == {
            "packages/react/src/Button-test.js": TestStatus.PASSED.value,
            "packages/layout/tests/index.test.js": TestStatus.FAILED.value,
        }

    @pytest.mark.parametrize("parser", [parse_log_carbon, parse_log_react_pdf])
    @pytest.mark.parametrize(
        "line",
        [
            "PASS src/Button-test.js",
            "PASS src/Button-test.js (845 ms)",
            "PASS src/Button-test.js (12.5 ms)",
            "PASS src/Button-test.js (845ms)",
            "PASS src/Button-test.js (1.23 s)",
            "PASS src/Button-test.js (1.23s)",
            "PASS src/Button-test.js (845 ms)   ",
        ],
    )
    def test_same_test_id_across_timing_formats(self, parser, line):
        assert parser(line, test_spec=None) == {
            "src/Button-test.js": TestStatus.PASSED.value
        }

    @pytest.mark.parametrize("parser", [parse_log_carbon, parse_log_react_pdf])
    def test_mid_line_parenthesized_duration_not_truncated(self, parser):
        log = "PASS src/debounce (10ms) helper.test.js"
        assert parser(log, test_spec=None) == {
            "src/debounce (10ms) helper.test.js": TestStatus.PASSED.value
        }
