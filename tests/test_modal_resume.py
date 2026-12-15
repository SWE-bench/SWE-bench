"""Resume a Modal run after only part of a result was written locally."""

import json
from contextlib import nullcontext
from types import SimpleNamespace

from swebench.harness import reporting
from swebench.harness.modal_eval import run_evaluation_modal as modal_runner


def test_modal_retries_instance_with_logs_but_no_report(tmp_path, monkeypatch):
    run_id = "resume"
    dataset = [{"instance_id": "owner__repo-1"}, {"instance_id": "owner__repo-2"}]
    predictions = {
        instance["instance_id"]: {
            **instance,
            "model_name_or_path": "model",
            "model_patch": "example patch",
        }
        for instance in dataset
    }
    ready_id, partial_id = predictions
    completed_dir = tmp_path / run_id / "model" / ready_id
    partial_dir = tmp_path / run_id / "model" / partial_id
    completed_dir.mkdir(parents=True)
    partial_dir.mkdir(parents=True)
    (completed_dir / "report.json").write_text(
        json.dumps({ready_id: {"resolved": True}})
    )
    (partial_dir / "run_instance.log").write_text("interrupted while saving artifacts")

    def starmap(args, *, return_exceptions):
        assert return_exceptions
        assert [spec.instance_id for spec, *_ in args] == [partial_id]
        return [
            modal_runner.TestOutput(
                instance_id=partial_id,
                test_output="finished",
                report_json_str=json.dumps({partial_id: {"resolved": True}}),
                run_instance_log="resumed",
                patch_diff="example patch",
                log_dir=partial_dir,
                errored=False,
            )
        ]

    monkeypatch.setattr(modal_runner, "RUN_EVALUATION_LOG_DIR", tmp_path)
    monkeypatch.setattr(reporting, "RUN_EVALUATION_LOG_DIR", tmp_path)
    monkeypatch.setattr(
        modal_runner, "make_test_spec", lambda instance: SimpleNamespace(**instance)
    )
    monkeypatch.setattr(modal_runner.modal, "enable_output", nullcontext)
    monkeypatch.setattr(modal_runner, "app", SimpleNamespace(run=nullcontext))
    monkeypatch.setattr(
        modal_runner, "run_instance_modal", SimpleNamespace(starmap=starmap)
    )

    modal_runner.run_instances_modal(predictions, dataset, dataset, run_id, timeout=600)

    assert json.loads((tmp_path / run_id / "results.json").read_text())[
        "resolved_ids"
    ] == [
        ready_id,
        partial_id,
    ]
