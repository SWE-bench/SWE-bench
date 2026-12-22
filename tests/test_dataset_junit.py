import json

import pytest
from typer.testing import CliRunner

from swebench.cli.dataset import dataset_app


def compare(tmp_path, candidate, baseline=None):
    before = tmp_path / "before.xml"
    after = tmp_path / "after.xml"
    if baseline is None:
        baseline = '<testsuite><testcase name="bug"><failure/></testcase><testcase name="old"/></testsuite>'
    before.write_text(baseline)
    after.write_text(candidate)
    return CliRunner().invoke(
        dataset_app, ["check-junit", str(before), str(after), "--require", "::bug"]
    )


def test_repair(tmp_path):
    r = compare(
        tmp_path, '<testsuite><testcase name="old"/><testcase name="bug"/></testsuite>'
    )
    assert r.exit_code == 0, r.output
    assert json.loads(r.stdout) == {
        "fixed": ["::bug"],
        "protected_count": 1,
        "blocking": {},
    }


@pytest.mark.parametrize(
    "old,reason",
    [
        ("", "missing"),
        ('<testcase name="old"><skipped/></testcase>', "skipped"),
        ('<testcase name="old"><error/></testcase>', "error"),
        ('<testcase name="old"><failure/></testcase>', "failed"),
    ],
)
def test_regression(tmp_path, old, reason):
    r = compare(tmp_path, f'<testsuite><testcase name="bug"/>{old}</testsuite>')
    assert r.exit_code == 1
    assert json.loads(r.stdout)["blocking"] == {"::old": reason}


@pytest.mark.parametrize(
    "bad",
    [
        "<broken",
        "<testsuite/>",
        '<testsuite><testcase name="bug"/><testcase name="bug"/></testsuite>',
        '<testsuite tests="2"><testcase name="bug"/></testsuite>',
        '<testsuite errors="1"><testcase name="bug"/></testsuite>',
        '<testsuite><testcase name="bug" status="notrun"/></testsuite>',
    ],
)
def test_invalid_report(tmp_path, bad):
    assert compare(tmp_path, bad).exit_code == 2


def test_require_reproduction(tmp_path):
    green = '<testsuite><testcase name="bug"/></testsuite>'
    r = compare(tmp_path, green, green)
    assert r.exit_code == 2
    assert "not failing on the baseline" in r.output


def test_skip_does_not_fix_and_new_failure_blocks(tmp_path):
    r = compare(
        tmp_path,
        '<testsuite><testcase name="old"/><testcase name="bug"><skipped/></testcase><testcase name="new"><failure/></testcase></testsuite>',
    )
    assert r.exit_code == 1
    assert json.loads(r.stdout)["blocking"] == {"::bug": "skipped", "::new": "failed"}
