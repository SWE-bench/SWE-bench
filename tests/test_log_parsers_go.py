from swebench.harness.constants import TestStatus
from swebench.harness.log_parsers.go import parse_log_gotest

PASSING_RUN = """=== RUN   TestLexer
--- PASS: TestLexer (0.00s)
=== RUN   TestFormatter
--- PASS: TestFormatter (0.00s)
PASS
ok  \tgithub.com/caddyserver/caddy/v2/caddyconfig/caddyfile\t0.004s
"""

# Printed by an init() that calls os.Exit(0) before any test runs: no
# "=== RUN" lines and no package summary.
PRINTED_RESULTS_ONLY = """--- PASS: TestLexer (0.00s)
--- PASS: TestFormatter (0.00s)
ok  \tgithub.com/caddyserver/caddy/v2/caddyconfig/caddyfile\t0.004s
"""


def test_verbose_passing_run_is_parsed():
    result = parse_log_gotest(PASSING_RUN, test_spec=None)
    assert result == {
        "TestLexer": TestStatus.PASSED.value,
        "TestFormatter": TestStatus.PASSED.value,
    }


def test_results_without_started_tests_are_discarded():
    assert parse_log_gotest(PRINTED_RESULTS_ONLY, test_spec=None) == {}


def test_results_without_package_summary_are_discarded():
    log = "=== RUN   TestLexer\n--- PASS: TestLexer (0.00s)\n"
    assert parse_log_gotest(log, test_spec=None) == {}
