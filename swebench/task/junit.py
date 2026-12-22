"""Compare two local pytest JUnit reports during task construction."""

from pathlib import Path
from xml.etree import ElementTree


def _read_cases(path: Path) -> dict[str, str]:
    try:
        root = ElementTree.parse(path).getroot()
    except ElementTree.ParseError as e:
        raise ValueError(f"{path}: invalid XML: {e}") from e
    if root.tag not in ("testsuites", "testsuite"):
        raise ValueError(f"{path}: expected a JUnit report")
    cases = {}
    for node in root.iter("testcase"):
        name = node.get("name")
        if not name:
            raise ValueError(f"{path}: unnamed testcase")
        key = f"{node.get('classname', '')}::{name}"
        if key in cases:
            raise ValueError(f"{path}: ambiguous testcase {key}")
        flags = {child.tag for child in node}
        if flags - {
            "error",
            "failure",
            "skipped",
            "system-out",
            "system-err",
            "properties",
        }:
            raise ValueError(f"{path}: unsupported testcase result for {key}")
        if "status" in node.attrib:
            raise ValueError(f"{path}: expected pytest JUnit, not status attributes")
        if "error" in flags:
            status = "error"
        elif "failure" in flags:
            status = "failed"
        elif "skipped" in flags:
            status = "skipped"
        else:
            status = "passed"
        cases[key] = status
    if not cases:
        raise ValueError(f"{path}: no test cases")
    for suite in root.iter():
        if suite.tag not in ("testsuite", "testsuites"):
            continue
        for field, tag in (
            ("tests", "testcase"),
            ("errors", "error"),
            ("failures", "failure"),
            ("skipped", "skipped"),
        ):
            if field in suite.attrib and int(suite.attrib[field]) != sum(
                1 for _ in suite.iter(tag)
            ):
                raise ValueError(f"{path}: inconsistent {field} count")
    return cases


def compare_junit(baseline: Path, candidate: Path, required: list[str]) -> dict:
    """Require an observed failure and protect all baseline passes.

    Report IDs belong to JUnit. They need not match the harness log parser's IDs.
    """
    before, after = _read_cases(baseline), _read_cases(candidate)
    if not required:
        raise ValueError("specify at least one required failure")
    missing = sorted(key for key in set(required) if before.get(key) != "failed")
    if missing:
        raise ValueError(f"not failing on the baseline: {', '.join(missing)}")
    protected = {k for k, state in before.items() if state == "passed"}
    check = protected | set(required)
    blocked = {
        k: after.get(k, "missing")
        for k in sorted(before.keys() | after.keys())
        if (k in check and after.get(k) != "passed")
        or after.get(k) in ("failed", "error")
    }
    return {
        "fixed": sorted(k for k in set(required) if after.get(k) == "passed"),
        "protected_count": len(protected),
        "blocking": blocked,
    }
