from swebench.harness.constants import TestStatus as Status
from swebench.harness.log_parsers.rust import parse_log_cargo


def test_cargo_preserves_annotated_test_names_and_outcomes():
    log = """
running 6 tests
test ordinary ... ok
test errors::rejects_empty - should panic ... ok
test errors::accepts_empty - should panic ... FAILED
test slow ... ignored
test large ... ignored, requires example data
test failed ... FAILED
"""
    assert parse_log_cargo(log, None) == {
        "ordinary": Status.PASSED.value,
        "errors::rejects_empty": Status.PASSED.value,
        "errors::accepts_empty": Status.FAILED.value,
        "slow": Status.SKIPPED.value,
        "large": Status.SKIPPED.value,
        "failed": Status.FAILED.value,
    }
