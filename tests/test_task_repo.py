"""A task repo is the source of truth for its dataset.

The tree has to round trip exactly: a patch that loses its CRLF no longer applies,
and an instance id that silently disappears shrinks a run without anyone noticing.
"""

import json

import pytest
import yaml

from swebench.task.repo import (
    asset_path,
    load_config,
    load_dockerfiles,
    load_task,
    load_task_repo,
    published_tasks,
    task_dirs,
)

CRLF_PATCH = "diff --git a/x b/x\r\n--- a/x\r\n+++ b/x\r\n+one\r\n"


def _config(repo, dataset="x/y-dataset", splits=("test",)):
    (repo / "sweb.yaml").write_text(
        yaml.safe_dump({"datasets": [dataset], "splits": list(splits)})
    )


def _task(repo, instance_id, **overrides):
    d = repo / "tasks" / instance_id
    (d / "test_assets").mkdir(parents=True)
    meta = {
        "instance_id": instance_id,
        "repo": "x/y",
        "version": "1.0",
        "split": "test",
        "datasets": ["x/y-dataset"],
        **overrides,
    }
    tests = {k: meta.pop(k) for k in ("FAIL_TO_PASS", "PASS_TO_PASS") if k in meta}
    (d / "tests.json").write_text(
        json.dumps(
            {
                "FAIL_TO_PASS": tests.get("FAIL_TO_PASS", ["test_a"]),
                "PASS_TO_PASS": tests.get("PASS_TO_PASS", []),
            }
        )
    )
    (d / "task.yaml").write_text(yaml.safe_dump(meta))
    (d / "gold.patch").write_text("gold")
    (d / "problem_statement.md").write_text(f"the issue for {instance_id}")
    (d / "eval.sh").write_text("#!/bin/bash\necho hi\n")
    (d / "Dockerfile").write_text(f"FROM scratch # {instance_id}")
    with open(d / "test.patch", "w", newline="") as fh:
        fh.write(CRLF_PATCH)
    return d


def test_load_task_reads_files_and_metadata(tmp_path):
    d = _task(tmp_path, "a__a-1", version="2.0")
    inst = load_task(d)
    assert inst["instance_id"] == "a__a-1"
    assert inst["version"] == "2.0"
    assert inst["patch"] == "gold"
    assert inst["problem_statement"] == "the issue for a__a-1"
    assert inst["eval_script"].startswith("#!/bin/bash")


def test_crlf_in_a_patch_survives(tmp_path):
    d = _task(tmp_path, "a__a-1")
    assert load_task(d)["test_patch"] == CRLF_PATCH


def test_load_task_repo_returns_every_task(tmp_path):
    for i in ("a__a-1", "b__b-2"):
        _task(tmp_path, i)
    assert [i["instance_id"] for i in load_task_repo(tmp_path)] == ["a__a-1", "b__b-2"]


def test_selecting_instances_keeps_the_requested_order(tmp_path):
    for i in ("a__a-1", "b__b-2"):
        _task(tmp_path, i)
    got = load_task_repo(tmp_path, ["b__b-2", "a__a-1"])
    assert [i["instance_id"] for i in got] == ["b__b-2", "a__a-1"]


def test_unknown_instance_id_is_an_error(tmp_path):
    _task(tmp_path, "a__a-1")
    # silently returning fewer instances would shrink a run without saying so
    with pytest.raises(KeyError, match="nope__nope-1"):
        load_task_repo(tmp_path, ["a__a-1", "nope__nope-1"])


def test_dockerfiles_are_keyed_by_instance_id(tmp_path):
    for i in ("a__a-1", "b__b-2"):
        _task(tmp_path, i)
    assert load_dockerfiles(tmp_path, ["a__a-1"]) == {"a__a-1": "FROM scratch # a__a-1"}


def test_assets_live_under_the_task(tmp_path):
    _task(tmp_path, "a__a-1")
    p = asset_path(tmp_path, "a__a-1", "rendering/expected.png")
    assert p == tmp_path / "tasks" / "a__a-1" / "test_assets" / "rendering" / "expected.png"


def test_a_directory_without_task_json_is_not_a_task(tmp_path):
    _task(tmp_path, "a__a-1")
    (tmp_path / "tasks" / "scratch").mkdir()
    assert [d.name for d in task_dirs(tmp_path)] == ["a__a-1"]


def test_missing_tasks_directory_is_an_error(tmp_path):
    with pytest.raises(FileNotFoundError):
        load_task_repo(tmp_path)


def test_config_names_the_destination(tmp_path):
    _config(tmp_path, dataset="SWE-bench/Example", splits=("dev", "test"))
    assert load_config(tmp_path)["datasets"] == ["SWE-bench/Example"]
    assert load_config(tmp_path)["splits"] == ["dev", "test"]


def test_config_without_a_dataset_is_an_error(tmp_path):
    (tmp_path / "sweb.yaml").write_text(yaml.safe_dump({"splits": ["test"]}))
    with pytest.raises(ValueError, match="does not name any datasets"):
        load_config(tmp_path)


def test_tasks_group_by_split(tmp_path):
    _config(tmp_path, splits=("dev", "test"))
    _task(tmp_path, "a__a-1", split="test")
    _task(tmp_path, "b__b-2", split="dev")
    grouped = published_tasks(tmp_path)["x/y-dataset"]
    assert [i["instance_id"] for i in grouped["test"]] == ["a__a-1"]
    assert [i["instance_id"] for i in grouped["dev"]] == ["b__b-2"]


def test_unpublished_splits_stay_out_of_the_dataset(tmp_path):
    """A deprecated task keeps its directory but never reaches the dataset."""
    _config(tmp_path, splits=("test",))
    _task(tmp_path, "a__a-1", split="test")
    _task(tmp_path, "b__b-2", split="deprecated")
    grouped = published_tasks(tmp_path)["x/y-dataset"]
    assert [i["instance_id"] for i in grouped["test"]] == ["a__a-1"]
    assert "deprecated" not in grouped
    # still present in the tree, so it can be built by id
    assert len(load_task_repo(tmp_path)) == 2


def test_a_task_repo_run_is_scoped_to_its_split(tmp_path):
    """A dataset is one split already; a task repo holds them all at once.

    Without this the multimodal repo evaluates its dev and deprecated tasks
    alongside test, which quietly changes what a `--gold` run reports.
    """
    from swebench.harness.run_evaluation import load_instances

    _config(tmp_path, splits=("dev", "test"))
    _task(tmp_path, "a__a-1", split="test")
    _task(tmp_path, "b__b-2", split="dev")
    _task(tmp_path, "c__c-3", split="deprecated")

    got = load_instances("unused", "test", None, str(tmp_path))
    assert [i["instance_id"] for i in got] == ["a__a-1"]
    got = load_instances("unused", "dev", None, str(tmp_path))
    assert [i["instance_id"] for i in got] == ["b__b-2"]


def test_named_ids_are_honoured_from_any_split(tmp_path):
    """An instance under repair can be run by name from an unpublished split."""
    from swebench.harness.run_evaluation import load_instances

    _config(tmp_path, splits=("test",))
    _task(tmp_path, "a__a-1", split="test")
    _task(tmp_path, "c__c-3", split="deprecated")

    got = load_instances("unused", "test", ["c__c-3"], str(tmp_path))
    assert [i["instance_id"] for i in got] == ["c__c-3"]


def test_an_empty_split_names_what_the_repo_holds(tmp_path):
    """A silently empty run looks like a pass, so it has to be an error."""
    from swebench.harness.run_evaluation import load_instances

    _config(tmp_path, splits=("test",))
    _task(tmp_path, "a__a-1", split="py_noop")

    with pytest.raises(ValueError, match="no tasks in split 'test'.*py_noop"):
        load_instances("unused", "test", None, str(tmp_path))


def test_named_gold_prediction_from_an_unpublished_split(tmp_path, monkeypatch):
    from swebench.harness import run_evaluation
    from swebench.harness.utils import get_predictions_from_file

    monkeypatch.setattr(run_evaluation, "RUN_EVALUATION_LOG_DIR", tmp_path / "logs")
    _config(tmp_path, splits=("test",))
    _task(tmp_path, "a__a-1", split="test")
    _task(tmp_path, "c__c-3", split="deprecated")
    repo = str(tmp_path)
    ids = ["c__c-3"]
    gold = get_predictions_from_file("gold", "unused", "test", repo, ids)
    predictions = {p["instance_id"]: p for p in gold}

    def select(requested):
        return run_evaluation.get_dataset_from_preds(
            "unused", "test", requested, predictions, "run", False, task_repo=repo
        )

    assert [i["instance_id"] for i in select(ids)] == ids
    # Ordinary runs must still respect the split.
    with pytest.raises(ValueError, match="c__c-3"):
        select(None)

    # A full predictions file may also have valid, unselected tasks.
    predictions["a__a-1"] = {**gold[0], "instance_id": "a__a-1"}
    assert [i["instance_id"] for i in select(ids)] == ids
    predictions["unknown"] = {**gold[0], "instance_id": "unknown"}
    with pytest.raises(ValueError, match="unknown"):
        select(ids)
