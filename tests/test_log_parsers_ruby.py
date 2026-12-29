"""RSpec transformed-JSON logs report pending examples as ``- pending``.

The parser already had a pending -> SKIPPED branch, but its pattern only
matched passed/failed, so pending examples were dropped from the status map
and a PASS_TO_PASS pending test graded as a regression instead of skipped.
"""

from swebench.harness.log_parsers.ruby import parse_log_rspec_transformed_json


def test_rspec_pending_is_recorded_as_skipped():
    log = "example a - passed\nexample b - pending\nexample c - failed\n"
    assert parse_log_rspec_transformed_json(log, None) == {
        "example a": "PASSED",
        "example b": "SKIPPED",
        "example c": "FAILED",
    }
