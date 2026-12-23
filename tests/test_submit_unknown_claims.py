"""A claimed instance must belong to the selected dataset to be verifiable."""

import json

import pytest

from swebench.submit import verify as ver


@pytest.fixture
def submission(tmp_path, monkeypatch):
    entry = tmp_path / "entry"
    (entry / "results").mkdir(parents=True)
    logs = tmp_path / "logs"
    logs.mkdir()
    monkeypatch.setattr(
        "datasets.load_dataset", lambda *a, **k: [{"instance_id": "known-1"}]
    )
    monkeypatch.setattr("swebench.submit.package._grade", lambda *a, **k: True)
    return entry, logs


def write_claims(entry, claims):
    (entry / "results/results.json").write_text(json.dumps({"resolved": claims}))


@pytest.mark.parametrize("artifacts", ["absent", "directory", "complete"])
def test_unknown_claim_is_unbacked_even_with_an_artifact_directory(
    submission, artifacts
):
    entry, logs = submission
    write_claims(entry, ["unknown-9"])
    if artifacts != "absent":
        directory = logs / "unknown-9"
        directory.mkdir()
        if artifacts == "complete":
            (directory / "patch.diff").write_text("patch")
            (directory / "test_output.txt").write_text("output")
    result = ver.verify(entry, "verified", logs_dir=logs)
    assert not result.ok
    assert result.unbacked_claims == ["unknown-9"]
    assert result.n_checked == 0


def test_known_claims_are_checked_alongside_unknown_claims(submission):
    entry, logs = submission
    write_claims(entry, ["known-1", "unknown-9"])
    for iid in ["known-1", "unknown-9"]:
        directory = logs / iid
        directory.mkdir()
        (directory / "patch.diff").write_text("patch")
        (directory / "test_output.txt").write_text("output")
    result = ver.verify(entry, "verified", logs_dir=logs)
    assert result.n_checked == 1
    assert result.unbacked_claims == ["unknown-9"]
    assert not result.ok


def test_unclaimed_foreign_artifacts_do_not_fail_verification(submission):
    entry, logs = submission
    write_claims(entry, [])
    (logs / "unknown-9").mkdir()
    result = ver.verify(entry, "verified", logs_dir=logs)
    assert result.ok
    assert result.unbacked_claims == []


def test_known_claim_with_complete_artifacts_still_passes(submission):
    entry, logs = submission
    write_claims(entry, ["known-1"])
    directory = logs / "known-1"
    directory.mkdir()
    (directory / "patch.diff").write_text("patch")
    (directory / "test_output.txt").write_text("output")
    result = ver.verify(entry, "verified", logs_dir=logs)
    assert result.ok
    assert result.n_checked == 1
