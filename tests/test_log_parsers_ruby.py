from swebench.harness.constants import TestStatus
from swebench.harness.log_parsers.ruby import parse_log_rspec_transformed_json


class TestParseLogRspecTransformedJson:
    """Tests for parse_log_rspec_transformed_json pending/skipped handling."""

    def test_parses_passed_failed_and_pending_outcomes(self):
        log = """spec/fastlane_spec.rb:10 - passed
spec/fastlane_spec.rb:20 - pending
spec/fastlane_spec.rb:30 - failed
"""
        result = parse_log_rspec_transformed_json(log, test_spec=None)
        assert result == {
            "spec/fastlane_spec.rb:10": TestStatus.PASSED.value,
            "spec/fastlane_spec.rb:20": TestStatus.SKIPPED.value,
            "spec/fastlane_spec.rb:30": TestStatus.FAILED.value,
        }
