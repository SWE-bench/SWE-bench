import unittest
from swebench.harness.utils import make_test_spec, run_threadpool


class UtilTests(unittest.TestCase):
    def test_run_threadpool_all_failures(self):
        def failing_func(_):
            raise ValueError("Test error")

        payloads = [(1,), (2,), (3,)]
        succeeded, failed = run_threadpool(failing_func, payloads, max_workers=2)
        self.assertEqual(len(succeeded), 0)
        self.assertEqual(len(failed), 3)


def test_pylint_eval_command_reports_skipped_node_ids():
    instance = {
        "instance_id": "pylint-dev__pylint-7277",
        "image": "pylint",
        "repo": "pylint-dev/pylint",
        "version": "2.15",
        "FAIL_TO_PASS": [],
        "PASS_TO_PASS": [],
        "log_parser": "parse_log_pylint",
        "eval_type": "pass_and_fail",
        "eval_script": (
            ": '>>>>> Start Test Output'\n"
            "pytest -rA tests/test_self.py\n"
            ": '>>>>> End Test Output'\n"
        ),
    }
    assert (
        "pytest -v -rA tests/test_self.py" in make_test_spec(instance).eval_script_list
    )
    instance["log_parser"] = "parse_log_pytest"
    assert "pytest -rA tests/test_self.py" in make_test_spec(instance).eval_script_list
