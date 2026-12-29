from types import SimpleNamespace
from unittest.mock import Mock, patch

import pytest
from typer.testing import CliRunner

from swebench.cli.cli import app
from swebench.harness import remove_containers


def _clean(*args):
    containers = {
        name: SimpleNamespace(name=f"sweb.eval.{name}", remove=Mock())
        for name in ("a.demo", "b.demo", "c.demo", "a.other")
    }
    with patch.object(remove_containers, "_docker_client") as client:
        client.return_value.containers.list.return_value = containers.values()
        result = CliRunner().invoke(app, ["images", "clean", "--run-id", "demo", *args])

    assert result.exit_code == 0, result.exception
    return {name for name, container in containers.items() if container.remove.called}


@pytest.mark.parametrize(
    "filename, contents, expected",
    [
        ("preds.json", '[{"instance_id": "a"}]', {"a.demo"}),
        ("preds", '[{"instance_id": "a"}]', {"a.demo"}),
        ("preds.json", '{"a": {"instance_id": "a"}}', {"a.demo"}),
        (
            "preds.jsonl",
            '{"instance_id": "a"}\n{"instance_id": "b"}\n',
            {"a.demo", "b.demo"},
        ),
        ("preds.json", "[]", set()),
        ("preds.json", "{}", set()),
        ("preds.jsonl", "", set()),
    ],
)
def test_clean_by_predictions_and_run(tmp_path, filename, contents, expected):
    path = tmp_path / filename
    path.write_text(contents)

    assert _clean("-p", str(path)) == expected


def test_empty_predictions_keep_explicit_instances(tmp_path):
    path = tmp_path / "preds.json"
    path.write_text("[]")

    assert _clean("-p", str(path), "-i", "a") == {"a.demo"}


def test_run_only_still_cleans_the_whole_run():
    assert _clean() == {"a.demo", "b.demo", "c.demo"}


def test_invalid_prediction_aborts_before_cleanup(tmp_path):
    path = tmp_path / "preds.jsonl"
    path.write_text('{"instance_id": "a"}\n{}\n')

    with patch.object(remove_containers, "_docker_client") as client:
        with pytest.raises(ValueError, match="instance_id"):
            remove_containers.main(predictions_path=path, run_id="demo")
        client.assert_not_called()
