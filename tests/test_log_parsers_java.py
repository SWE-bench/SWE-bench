from swebench.harness.constants import TestStatus
from swebench.harness.log_parsers.java import parse_log_gradle_custom, parse_log_maven


class TestParseLogGradleCustom:
    """Tests for parse_log_gradle_custom used by Apache Lucene and RxJava."""

    def test_parse_pass_and_fail(self):
        """Test parsing normal output with passing and failing tests."""
        log = """com.example.Test > testOne PASSED
com.example.Test > testTwo FAILED
"""
        result = parse_log_gradle_custom(log, test_spec=None)

        assert len(result) == 2
        assert result["com.example.Test > testOne"] == TestStatus.PASSED.value
        assert result["com.example.Test > testTwo"] == TestStatus.FAILED.value

    def test_ignores_non_test_lines(self):
        """Test that task lines and other noise are ignored."""
        log = """> Task :test
WARNING: Some warning
com.example.Test > testMethod PASSED
BUILD SUCCESSFUL
"""
        result = parse_log_gradle_custom(log, test_spec=None)

        assert result == {"com.example.Test > testMethod": TestStatus.PASSED.value}

    def test_interleaved_logs_race_condition(self):
        """Test parsing when warnings split test name from status."""
        log = """com.example.Test > testOne PASSED
com.example.Test > testTwo
WARNING: interleaved output
PASSED
com.example.Test > testThree
FAILED
"""
        result = parse_log_gradle_custom(log, test_spec=None)

        assert len(result) == 3
        assert result["com.example.Test > testOne"] == TestStatus.PASSED.value
        assert result["com.example.Test > testTwo"] == TestStatus.PASSED.value
        assert result["com.example.Test > testThree"] == TestStatus.FAILED.value


class TestParseLogMaven:
    """Tests for parse_log_maven used by Gson, Druid, JavaParser."""

    def test_parse_sequential_output(self):
        """Test parsing when commands and results are sequential."""
        log = """+ mvnd test -B -Dtest=com.example.Test#testOne
[INFO] BUILD SUCCESS
+ mvnd test -B -Dtest=com.example.Test#testTwo
[INFO] BUILD FAILURE
"""
        result = parse_log_maven(log, test_spec=None)

        assert len(result) == 2
        assert result["com.example.Test#testOne"] == TestStatus.PASSED.value
        assert result["com.example.Test#testTwo"] == TestStatus.FAILED.value

    def test_interleaved_commands_race_condition(self):
        """Test parsing when multiple commands appear before their results."""
        log = """+ mvnd test -B -Dtest=com.example.Test#testOne
+ mvnd test -B -Dtest=com.example.Test#testTwo
[INFO] BUILD SUCCESS
[INFO] BUILD SUCCESS
+ mvnd test -B -Dtest=com.example.Test#testThree
[INFO] BUILD FAILURE
"""
        result = parse_log_maven(log, test_spec=None)

        assert len(result) == 3
        assert result["com.example.Test#testOne"] == TestStatus.PASSED.value
        assert result["com.example.Test#testTwo"] == TestStatus.PASSED.value
        assert result["com.example.Test#testThree"] == TestStatus.FAILED.value

    def test_missing_build_result_does_not_shift_later_tests(self):
        log = """+ mvnd test -Dtest=Example#first
[INFO] Processing build on daemon 7270f9c1
Exception in thread "main" org.mvndaemon.mvnd.common.DaemonException$StaleAddressException: disconnected
+ mvnd test -Dtest=Example#second
[INFO] Processing build on daemon 2a2a1fa0
[INFO] BUILD SUCCESS
+ mvnd test -Dtest=Example#third
[INFO] Processing build on daemon 2a2a1fa0
[INFO] BUILD FAILURE
"""
        assert parse_log_maven(log, test_spec=None) == {
            "Example#second": TestStatus.PASSED.value,
            "Example#third": TestStatus.FAILED.value,
        }

    def test_incomplete_group_does_not_guess_which_result_is_missing(self):
        log = """+ mvnd test -Dtest=Example#completed
[INFO] BUILD SUCCESS
+ mvnd test -Dtest=Example#first
+ mvnd test -Dtest=Example#second
[INFO] BUILD SUCCESS
+ mvnd test -Dtest=Example#third
[INFO] BUILD FAILURE
"""
        assert parse_log_maven(log, test_spec=None) == {
            "Example#completed": TestStatus.PASSED.value,
        }

    def test_connection_failure_precedes_daemon_start(self):
        log = """+ mvnd test -Dtest=Example#first
Exception in thread "main" org.mvndaemon.mvnd.common.DaemonException$ConnectException: timeout
+ mvnd test -Dtest=Example#second
[INFO] Processing build on daemon 0d53a000
[INFO] BUILD FAILURE
"""
        assert parse_log_maven(log, test_spec=None) == {
            "Example#second": TestStatus.FAILED.value,
        }

    def test_conflicting_daemon_events_do_not_shift_results(self):
        # The exception arrived late. There are two terminal events in
        # the second run, so we cannot safely attribute the success.
        log = """+ mvnd test -Dtest=Example#first
[INFO] Processing build on daemon 7270f9c1
+ mvnd test -Dtest=Example#second
[INFO] Processing build on daemon 2a2a1fa0
Exception in thread "main" org.mvndaemon.mvnd.common.DaemonException$StaleAddressException: disconnected
[INFO] BUILD SUCCESS
"""
        assert parse_log_maven(log, test_spec=None) == {}
        assert parse_log_maven(log + "[INFO] BUILD FAILURE\n", test_spec=None) == {}

    def test_interleaved_results_keep_their_order_across_commands(self):
        log = """+ mvnd test -Dtest=Example#first
+ mvnd test -Dtest=Example#second
[INFO] BUILD SUCCESS
+ mvnd test -Dtest=Example#third
[INFO] BUILD FAILURE
[INFO] BUILD SUCCESS
"""
        assert parse_log_maven(log, test_spec=None) == {
            "Example#first": TestStatus.PASSED.value,
            "Example#second": TestStatus.FAILED.value,
            "Example#third": TestStatus.PASSED.value,
        }

    def test_setup_build_cannot_fill_a_gap_in_the_test_results(self):
        log = """[INFO] BUILD SUCCESS
+ mvnd test -Dtest=Example#first
+ mvnd test -Dtest=Example#second
[INFO] BUILD FAILURE
"""
        assert parse_log_maven(log, test_spec=None) == {}

    def test_results_before_all_shell_traces(self):
        log = """[INFO] BUILD SUCCESS
[INFO] BUILD FAILURE
+ mvnd test -Dtest=Example#first
+ mvnd test -Dtest=Example#second
"""
        assert parse_log_maven(log, test_spec=None) == {
            "Example#first": TestStatus.PASSED.value,
            "Example#second": TestStatus.FAILED.value,
        }

    def test_delayed_build_result_after_marker(self):
        """Test when BUILD SUCCESS appears after end marker due to buffering."""
        log = """+ mvnd test -B -Dtest=com.example.Test#testOne
[INFO] BUILD SUCCESS
+ mvnd test -B -Dtest=com.example.Test#testTwo
+ : '>>>>> End Test Output'
+ git checkout somefile.java
[INFO] BUILD SUCCESS
"""
        result = parse_log_maven(log, test_spec=None)

        assert len(result) == 2
        assert result["com.example.Test#testOne"] == TestStatus.PASSED.value
        assert result["com.example.Test#testTwo"] == TestStatus.PASSED.value
