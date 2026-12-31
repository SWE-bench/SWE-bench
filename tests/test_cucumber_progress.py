from types import SimpleNamespace
from unittest import TestCase

from swebench.harness.constants import TestStatus
from swebench.harness.log_parsers.ruby import parse_log_jekyll


class CucumberProgressTests(TestCase):
    spec = SimpleNamespace(instance_id="jekyll__jekyll-8771")
    name = "features/post_data.feature:30  Scenario: Use page.name variable"

    def test_incomplete_scenarios_do_not_pass(self):
        for steps, expected in [
            ("..U-", TestStatus.FAILED),
            ("..A-", TestStatus.FAILED),
            ("..P-", TestStatus.SKIPPED),
            ("..--", TestStatus.SKIPPED),
            ("..F--", TestStatus.FAILED),
            ("F--", TestStatus.FAILED),
        ]:
            with self.subTest(steps=steps):
                self.assertEqual(
                    parse_log_jekyll(f"{self.name} {steps} (0.123s)", self.spec),
                    {self.name: expected.value},
                )

    def test_all_steps_pass(self):
        for steps in [".", "...", "... (1.2e-05s)"]:
            with self.subTest(steps=steps):
                self.assertEqual(
                    parse_log_jekyll(f"{self.name} {steps}", self.spec),
                    {self.name: TestStatus.PASSED.value},
                )

    def test_ignore_unrelated_output(self):
        log = f"Section A\n{self.name} ... more text\n1 scenario (1 passed)"
        self.assertEqual(parse_log_jekyll(log, self.spec), {})
