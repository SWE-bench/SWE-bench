from unittest import TestCase

from swebench.harness.log_parsers.c import parse_log_googletest


class GoogleTestParserTests(TestCase):
    def test_timing_is_optional(self):
        for suffix in ("", " (2 ms)"):
            with self.subTest(suffix=suffix):
                log = (
                    f"[       OK ] Format.Basic{suffix}\n"
                    f"[  FAILED  ] Format.Width{suffix}\n"
                    f"[  SKIPPED ] Format.Locale{suffix}\n"
                    "[  FAILED  ] 1 test, listed below:\n"
                    "[  FAILED  ] Format.Width\n"
                    "[  SKIPPED ] 1 test"
                )
                self.assertEqual(
                    parse_log_googletest(log, test_spec=None),
                    {
                        "Format.Basic": "PASSED",
                        "Format.Width": "FAILED",
                        "Format.Locale": "SKIPPED",
                    },
                )

    def test_parameter_details_are_not_part_of_the_test_id(self):
        log = (
            "[  FAILED  ] Values/Format.Width/0, where GetParam() = 10 (1 ms)\n"
            "[  FAILED  ] Values/Format.Width/0, where GetParam() = 10"
        )
        self.assertEqual(
            parse_log_googletest(log, test_spec=None),
            {"Values/Format.Width/0": "FAILED"},
        )
