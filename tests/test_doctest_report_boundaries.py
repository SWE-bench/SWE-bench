import unittest

from swebench.harness.log_parsers.c import parse_log_doctest


class DoctestReportTests(unittest.TestCase):
    report = (
        '<doctest binary="unit"><TestSuite><TestCase name="parse">'
        '<SubCase name="valid"><Expression success="true"/></SubCase>'
        '<SubCase name="invalid"><Expression success="false"/></SubCase>'
        "</TestCase></TestSuite></doctest>"
    )

    def test_interrupted_report_does_not_emit_partial_results(self):
        partial = self.report.removesuffix("</doctest>")
        for suffix in ("", "</docte", "\nTerminated\n"):
            with self.subTest(suffix=suffix):
                log = "running tests\n" + partial + suffix
                self.assertEqual(parse_log_doctest(log, None), {})

    def test_complete_report_between_runner_messages(self):
        log = "running tests\n" + self.report + "\ndone"
        self.assertEqual(
            parse_log_doctest(log, None),
            {"parse > valid": "PASSED", "parse > invalid": "FAILED"},
        )

    def test_missing_opening_tag(self):
        self.assertEqual(parse_log_doctest("no report\n</doctest>", None), {})
