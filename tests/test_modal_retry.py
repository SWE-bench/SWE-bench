import json
from contextlib import nullcontext
from types import SimpleNamespace

import pytest

from swebench.harness import reporting, run_evaluation
from swebench.harness.modal_eval import run_evaluation_modal as modal_runner


@pytest.mark.parametrize("entrypoint", ["cli", "runner"])
@pytest.mark.parametrize(
    "failure_report",
    [None, "", '{"owner__repo-3":', "null", '{"owner__repo-3":{"resolved":"false"}}'],
)
def test_modal_resume_retries_failed_report(
    tmp_path, monkeypatch, entrypoint, failure_report
):
    run_id = "resume"
    resolved, unresolved, failed = ("owner__repo-1", "owner__repo-2", "owner__repo-3")
    dataset = [{"instance_id": instance} for instance in (resolved, unresolved, failed)]
    predictions = {
        row["instance_id"]: {
            **row,
            "model_name_or_path": "org/model",
            "model_patch": "example patch",
        }
        for row in dataset
    }
    run_dir = tmp_path / run_id
    model_dir = run_dir / "org__model"
    calls = []

    def starmap(args, *, return_exceptions):
        assert return_exceptions
        calls.append([spec.instance_id for spec, *_ in args])
        results = []
        for instance in calls[-1]:
            errored = instance == failed and len(calls) <= 2
            results.append(
                modal_runner.TestOutput(
                    instance_id=instance,
                    test_output="finished" if not errored else "",
                    report_json_str=""
                    if errored
                    else json.dumps({instance: {"resolved": instance != unresolved}}),
                    run_instance_log="transient sandbox failure"
                    if errored
                    else "finished",
                    patch_diff="example patch",
                    log_dir=model_dir / instance,
                    errored=errored,
                )
            )
        return results

    for module in (run_evaluation, modal_runner, reporting):
        monkeypatch.setattr(module, "RUN_EVALUATION_LOG_DIR", tmp_path)
    monkeypatch.setattr(run_evaluation, "load_instances", lambda *args: dataset)
    monkeypatch.setattr(
        run_evaluation, "get_predictions_from_file", lambda *args: predictions.values()
    )
    monkeypatch.setattr(run_evaluation, "validate_modal_credentials", lambda: None)
    monkeypatch.setattr(
        modal_runner, "make_test_spec", lambda instance: SimpleNamespace(**instance)
    )
    monkeypatch.setattr(modal_runner.modal, "enable_output", nullcontext)
    monkeypatch.setattr(modal_runner, "app", SimpleNamespace(run=nullcontext))
    monkeypatch.setattr(
        modal_runner, "run_instance_modal", SimpleNamespace(starmap=starmap)
    )

    def run():
        if entrypoint == "cli":
            run_evaluation.main(
                "unused", "test", [], "unused", 1, 4096, run_id, 60, False, True
            )
        else:
            modal_runner.run_instances_modal(predictions, dataset, dataset, run_id, 60)

    run()
    assert calls == [[resolved, unresolved, failed]]
    assert (
        model_dir / failed / "run_instance.log"
    ).read_text() == "transient sandbox failure"
    failed_report = model_dir / failed / "report.json"
    assert not failed_report.exists()
    if failure_report is not None:
        failed_report.write_text(failure_report)

    run()
    assert calls == [[resolved, unresolved, failed], [failed]]
    if failure_report is not None:
        assert failed_report.read_text() == failure_report
    summary = json.loads((run_dir / "results.json").read_text())
    assert summary["completed_ids"] == [resolved, unresolved]
    assert summary["resolved_ids"] == [resolved]
    assert summary["unresolved_ids"] == [unresolved]
    assert summary["error_ids"] == [failed]

    run()
    assert calls == [[resolved, unresolved, failed], [failed], [failed]]
    summary = json.loads((run_dir / "results.json").read_text())
    assert summary["resolved_ids"] == [resolved, failed]
    assert summary["unresolved_ids"] == [unresolved]
    assert summary["error_ids"] == []

    run()
    assert len(calls) == 3
