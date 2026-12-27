import re

from swebench.harness.constants import TestStatus
from swebench.types import TestSpec


def parse_log_gotest(log: str, test_spec: TestSpec) -> dict[str, str]:
    """
    Parser for test logs generated with 'go test'

    Args:
        log (str): log content
        test_spec (TestSpec): test spec (unused)
    Returns:
        dict: test case to test status mapping
    """
    test_status_map = {}

    # Pattern to match test result lines
    pattern = r"^--- (PASS|FAIL|SKIP): (.+) \((.+)\)$"

    for line in log.split("\n"):
        match = re.match(pattern, line.strip())
        if match:
            status, test_name, _duration = match.groups()
            # go test -v can repeat a name across packages or with -count.
            # A failure blocks both resolution and maintenance, while a skip
            # only blocks resolution. Keep the most restrictive result.
            if status == "FAIL":
                test_status_map[test_name] = TestStatus.FAILED.value
            elif (
                status == "SKIP"
                and test_status_map.get(test_name) != TestStatus.FAILED.value
            ):
                test_status_map[test_name] = TestStatus.SKIPPED.value
            elif status == "PASS":
                test_status_map.setdefault(test_name, TestStatus.PASSED.value)

    return test_status_map


MAP_REPO_TO_PARSER_GO = {
    "caddyserver/caddy": parse_log_gotest,
    "hashicorp/terraform": parse_log_gotest,
    "prometheus/prometheus": parse_log_gotest,
    "gohugoio/hugo": parse_log_gotest,
    "gin-gonic/gin": parse_log_gotest,
}
