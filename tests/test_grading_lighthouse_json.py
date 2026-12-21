import json

import pytest

from swebench.harness.constants import END_TEST_OUTPUT, START_TEST_OUTPUT, TEST_EXIT_CODE
from swebench.harness.grading import get_eval_report
from swebench.types import TestSpec as SWEbenchTestSpec


def mocha_report(passes=(), failures=(), pending=()):
    def tests(titles):
        return [{"title": title, "fullTitle": title, "duration": 1, "err": {}} for title in titles]

    return "./node_modules/.bin/mocha --reporter json\n" + json.dumps(
        {
            "stats": {"tests": len(passes) + len(failures) + len(pending)},
            "tests": tests(passes + failures + pending),
            "pending": tests(pending),
            "failures": tests(failures),
            "passes": tests(passes),
        },
        indent=2,
    )


@pytest.mark.parametrize(
    "reports,f2p,p2p,expected",
    [
        ([mocha_report(passes=("target", "existing"))], ["target"], ["existing"], True),
        (
            [mocha_report(passes=("target",)), mocha_report(passes=("existing",))],
            ["target"],
            ["existing"],
            True,
        ),
        ([mocha_report(passes=('reads "manifest.json"',))], ['reads "manifest.json"'], [], True),
        ([mocha_report(passes=(r"loads C:\fixtures",))], [r"loads C:\fixtures"], [], True),
        (
            [mocha_report(passes=("existing",), failures=("target",))],
            ["target"],
            ["existing"],
            False,
        ),
        (
            [mocha_report(passes=("existing",), pending=("target",))],
            ["target"],
            ["existing"],
            False,
        ),
        ([mocha_report(passes=("other",))], ["target"], [], False),
    ],
)
def test_legacy_lighthouse_grading_reads_mocha_result_arrays(tmp_path, reports, f2p, p2p, expected):
    test_spec = SWEbenchTestSpec(
        instance_id="lighthouse-regression",
        image="",
        eval_script_list=[],
        repo="GoogleChrome/lighthouse",
        version="2.0",
        FAIL_TO_PASS=f2p,
        PASS_TO_PASS=p2p,
        log_parser="parse_log_lighthouse",
        eval_type="pass_and_fail",
    )
    log_path = tmp_path / "test-output.txt"
    log_path.write_text(
        "\n".join([START_TEST_OUTPUT, *reports, END_TEST_OUTPUT, f"{TEST_EXIT_CODE}: 0"])
    )
    prediction = {"instance_id": test_spec.instance_id, "model_patch": "fixture patch"}
    result = get_eval_report(test_spec, prediction, str(log_path), include_tests_status=True)[
        test_spec.instance_id
    ]
    assert result["resolved"] == expected
