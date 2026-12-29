import json
from unittest.mock import Mock

import pytest
from fastcore.basics import AttrDict

from swebench.collect.print_pulls import log_all_pulls


@pytest.mark.parametrize(
    "max_pulls, cutoff_date, expected",
    [
        (None, None, [3, 2, 1]),
        (0, None, []),
        (1, None, [3]),
        (None, "20240102", [3, 2]),
        (1, "20240102", [3]),
        (3, "20240104", []),
    ],
)
def test_log_all_pulls_respects_limits(tmp_path, max_pulls, cutoff_date, expected):
    pulls = [
        AttrDict(number=day, created_at=f"2024-01-{day:02d}T00:00:00Z")
        for day in (3, 2, 1)
    ]
    repo = Mock()
    repo.get_all_pulls.return_value = iter(pulls)
    repo.extract_resolved_issues.return_value = []
    output = tmp_path / "pulls.jsonl"

    log_all_pulls(repo, str(output), max_pulls=max_pulls, cutoff_date=cutoff_date)

    rows = [json.loads(line) for line in output.read_text().splitlines()]
    assert [row["number"] for row in rows] == expected
    assert repo.extract_resolved_issues.call_count == len(expected)
    if max_pulls is not None and cutoff_date is None:
        # Consuming one more pull could fetch a whole new page from GitHub.
        assert list(repo.get_all_pulls.return_value) == pulls[max_pulls:]
