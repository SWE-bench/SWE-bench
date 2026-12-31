import re

from swebench.harness.constants import TestStatus
from swebench.types import TestSpec


def parse_log_maven(log: str, test_spec: TestSpec) -> dict[str, str]:
    """
    Parser for test logs generated with 'mvn test'.
    Annoyingly maven will not print the tests that have succeeded. For this log
    parser to work, each test must be run individually, and then we look for
    BUILD (SUCCESS|FAILURE) in the logs.

    Shell traces can run ahead of Maven output. Match a group in FIFO order
    only once all its results arrive. Otherwise one missing BUILD line can
    shift every later result to the preceding test.

    Args:
        log (str): log content
    Returns:
        dict: test case to test status mapping
    """
    test_status_map: dict[str, str] = {}
    pending_tests: list[str] = []
    pending_results: list[str] = []
    early_results: list[str] = []
    run_starts: list[int] = []
    interrupted = False
    daemon_error_pattern = (
        r'^Exception in thread "main" org\.mvndaemon\.mvnd\.common\.'
        r"DaemonException\$(StaleAddressException|ConnectException):"
    )

    # Get the test name from the command used to execute the test.
    # Assumes we run evaluation with set -x
    test_name_pattern = r"^.*-Dtest=(\S+).*$"
    result_pattern = r"^.*BUILD (SUCCESS|FAILURE)$"

    for line in log.split("\n"):
        test_name_match = re.match(test_name_pattern, line.strip())
        if test_name_match:
            pending_tests.append(test_name_match.groups()[0])

        # Record the position of each mvnd start in the stream of outcomes.
        # A daemon error alone doesn't identify the interrupted command.
        line = line.strip()
        if pending_tests and line.startswith("[INFO] Processing build on daemon "):
            run_starts.append(len(pending_results))
        if pending_tests and (error := re.match(daemon_error_pattern, line)):
            # A connection failure happens before the daemon starts the build.
            if error.group(1) == "ConnectException":
                run_starts.append(len(pending_results))
            interrupted = True
            pending_results.append(TestStatus.ERROR.value)
            continue

        result_match = re.match(result_pattern, line)
        if not result_match:
            continue
        status = (
            TestStatus.PASSED.value
            if result_match.group(1) == "SUCCESS"
            else TestStatus.FAILED.value
        )
        if not pending_tests:
            early_results.append(status)
            continue

        pending_results.append(status)
        if not interrupted and len(pending_results) == len(pending_tests):
            test_status_map.update(zip(pending_tests, pending_results))
            pending_tests.clear()
            pending_results.clear()
            run_starts.clear()

    if (
        interrupted
        and len(pending_results) == len(pending_tests)
        and run_starts == list(range(len(pending_tests)))
    ):
        # Each command has one run boundary and one terminal event.
        # Report only tests with an actual BUILD result.
        missing = []
        for name, outcome in zip(pending_tests, pending_results):
            if outcome == TestStatus.ERROR.value:
                missing.append(name)
            else:
                test_status_map[name] = outcome
        pending_tests = missing
    elif (
        not test_status_map
        and not pending_results
        and not run_starts
        and len(early_results) == len(pending_tests)
    ):
        # All results may precede the shell trace. Never use a stray setup
        # BUILD to fill a gap in a partially observed group.
        return dict(zip(pending_tests, early_results))

    if pending_tests:
        print(
            f"[WARNING] Maven log parser: {len(pending_tests)} test(s) "
            f"had no unambiguous BUILD result: {pending_tests}"
        )

    return test_status_map


def parse_log_ant(log: str, test_spec: TestSpec) -> dict[str, str]:
    test_status_map = {}

    pattern = r"^\s*\[junit\]\s+\[(PASS|FAIL|ERR)\]\s+(.*)$"

    for line in log.split("\n"):
        match = re.match(pattern, line.strip())
        if match:
            status, test_name = match.groups()
            if status == "PASS":
                test_status_map[test_name] = TestStatus.PASSED.value
            elif status in ["FAIL", "ERR"]:
                test_status_map[test_name] = TestStatus.FAILED.value

    return test_status_map


def parse_log_gradle_custom(log: str, test_spec: TestSpec) -> dict[str, str]:
    """
    Parser for test logs generated with 'gradle test'. Assumes that the
    pre-install script to update the gradle config has run.

    Handles race conditions where test name and status appear on different lines
    due to interleaved log output from concurrent processes.
    """
    test_status_map = {}

    # Pattern for normal case: test name and status on the same line
    # e.g., "com.example.Test > testMethod PASSED"
    # [^>] ensures we don't match lines starting with > (shell prompts, etc.)
    full_pattern = r"^([^>].+)\s+(PASSED|FAILED)$"

    # Pattern for test name without status (race condition case)
    # e.g., "com.example.Test > testMethod" followed by warnings, then "PASSED"
    # Must also start with [^>] for consistency
    test_name_pattern = r"^([^>]\S*\s+>\s+\S+)$"

    # Pattern for standalone status line
    status_only_pattern = r"^(PASSED|FAILED)$"

    pending_test_name = None

    for line in log.split("\n"):
        stripped = line.strip()

        # Check for full match (test name + status on same line)
        match = re.match(full_pattern, stripped)
        if match:
            test_name, status = match.groups()
            if status == "PASSED":
                test_status_map[test_name] = TestStatus.PASSED.value
            elif status == "FAILED":
                test_status_map[test_name] = TestStatus.FAILED.value
            pending_test_name = None
            continue

        # Check for test name without status
        test_name_match = re.match(test_name_pattern, stripped)
        if test_name_match:
            pending_test_name = test_name_match.group(1)
            continue

        # Check for standalone status (applies to pending test name)
        if pending_test_name:
            status_match = re.match(status_only_pattern, stripped)
            if status_match:
                status = status_match.group(1)
                if status == "PASSED":
                    test_status_map[pending_test_name] = TestStatus.PASSED.value
                elif status == "FAILED":
                    test_status_map[pending_test_name] = TestStatus.FAILED.value
                pending_test_name = None

    # Warn if there's a pending test without a result
    if pending_test_name:
        print(
            f"[WARNING] Gradle log parser: test had no status result: {pending_test_name}"
        )

    return test_status_map


MAP_REPO_TO_PARSER_JAVA = {
    "google/gson": parse_log_maven,
    "apache/druid": parse_log_maven,
    "javaparser/javaparser": parse_log_maven,
    "projectlombok/lombok": parse_log_ant,
    "apache/lucene": parse_log_gradle_custom,
    "reactivex/rxjava": parse_log_gradle_custom,
}
