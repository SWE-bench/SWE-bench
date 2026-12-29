import pytest

from swebench.harness.constants import TestStatus as Status
from swebench.harness.log_parsers.php import parse_log_phpunit


@pytest.mark.parametrize("newline", ["\n", "\r\n"])
@pytest.mark.parametrize("colors", [False, True])
def test_testdox_preserves_suite_and_status_across_output_formats(colors, newline):
    def style(text, code):
        return f"\x1b[{code}m{text}\x1b[0m" if colors else text

    log = newline.join(
        [
            style("Reader (ReaderTest)", "4"),
            style(" ✔ ", "32") + "Handles empty input",
            style(" ↩ ", "33") + "Reads remote file",
            "",
            style("Writer (WriterTest)", "4"),
            style(" ✘ ", "31") + "Handles empty input",
        ]
    )

    assert parse_log_phpunit(log, test_spec=None) == {
        "Reader > Handles empty input": Status.PASSED.value,
        "Reader > Reads remote file": Status.SKIPPED.value,
        "Writer > Handles empty input": Status.FAILED.value,
    }
