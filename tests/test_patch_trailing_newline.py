"""Regression tests for trailing-newline normalization on model patches (#738)."""

import shutil
import subprocess
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest

from swebench.harness.run_evaluation import GIT_APPLY_CMDS, run_instance
from swebench.harness.utils import ensure_patch_trailing_newline


def _git(cwd: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["git", *args],
        cwd=cwd,
        check=True,
        capture_output=True,
        text=True,
    )


def _init_repo(repo: Path) -> None:
    _git(repo, "init", "-q")
    _git(repo, "config", "user.email", "test@example.com")
    _git(repo, "config", "user.name", "Test")


def test_ensure_patch_trailing_newline_cases() -> None:
    assert ensure_patch_trailing_newline(None) == ""
    assert ensure_patch_trailing_newline("") == ""
    assert ensure_patch_trailing_newline("diff --git a/x b/x\n-1\n+2") == (
        "diff --git a/x b/x\n-1\n+2\n"
    )
    already_terminated = "diff --git a/x b/x\n-1\n+2\n"
    assert ensure_patch_trailing_newline(already_terminated) == already_terminated
    # Preserves trailing blank context lines (unlike rstrip() + "\n").
    trailing_blank_ctx = "diff --git a/x b/x\n@@ -1,2 +1,2 @@\n-1\n+2\n "
    assert ensure_patch_trailing_newline(trailing_blank_ctx) == (
        trailing_blank_ctx + "\n"
    )
    trailing_blank_ctx_lf = trailing_blank_ctx + "\n"
    assert ensure_patch_trailing_newline(trailing_blank_ctx_lf) == trailing_blank_ctx_lf


@pytest.mark.skipif(
    shutil.which("git") is None or shutil.which("patch") is None,
    reason="requires git and GNU patch binaries",
)
def test_v5_apply_chain_missing_trailing_lf_with_preinstall_hunk(
    tmp_path: Path,
) -> None:
    repo = tmp_path / "repo"
    repo.mkdir()
    _init_repo(repo)

    (repo / "a_tox.ini").write_text("[testenv]\ncommands = pytest\nextra = 1\n")
    (repo / "z_app.py").write_text("def fix():\n    return 1\n    # end\n")
    _git(repo, "add", ".")
    _git(repo, "commit", "-qm", "base")

    # Simulate a committed pre_install edit (as in SWE-bench Python eval images).
    (repo / "a_tox.ini").write_text("[testenv]\ncommands = pytest -rA\nextra = 1\n")
    _git(repo, "commit", "-qam", "SWE-bench")

    # Agent edits z_app.py; diff against base_commit includes both files.
    (repo / "z_app.py").write_text("def fix():\n    return 2\n    # end\n")
    raw_full = _git(repo, "diff", "HEAD~1").stdout
    _git(repo, "checkout", "-q", "--", ".")

    # Strip the final trailing LF (as observed in archived submissions / .strip()).
    assert raw_full.endswith("\n")
    raw_no_lf = raw_full[:-1]

    def run_chain(patch_text: str) -> tuple[bool, str | None]:
        pfile = tmp_path / "patch.diff"
        pfile.write_text(patch_text)
        applied = False
        applied_cmd = None
        for attempt, cmd in enumerate(GIT_APPLY_CMDS):
            if attempt:
                _git(repo, "checkout", "--", ".")
                _git(repo, "clean", "-fd")
            proc = subprocess.run(
                f"{cmd} {pfile}",
                shell=True,
                cwd=repo,
                capture_output=True,
                text=True,
            )
            if proc.returncode == 0:
                applied = True
                applied_cmd = cmd
                break
        if not applied:
            rev = subprocess.run(
                ["git", "apply", "--check", "--reverse", str(pfile)],
                cwd=repo,
                capture_output=True,
                text=True,
            )
            if rev.returncode == 0:
                applied = True
                applied_cmd = "reverse_check"
        return applied, applied_cmd

    # Without the trailing LF, every step in the v5.0.0+ chain fails.
    ok_raw, _ = run_chain(raw_no_lf)
    assert ok_raw is False

    _git(repo, "reset", "--hard", "HEAD")
    _git(repo, "clean", "-fd")

    # With ensure_patch_trailing_newline, git apply --verbose --3way applies cleanly.
    ok_norm, cmd_norm = run_chain(ensure_patch_trailing_newline(raw_no_lf))
    assert ok_norm is True
    assert cmd_norm == "git apply --verbose --3way"
    assert "return 2" in (repo / "z_app.py").read_text()
    assert "pytest -rA" in (repo / "a_tox.ini").read_text()


@pytest.mark.skipif(shutil.which("git") is None, reason="requires git binary")
def test_trailing_blank_context_and_no_eof_newline_preserved(tmp_path: Path) -> None:
    # 1. Patch whose final hunk line is a trailing blank context line missing its LF.
    repo1 = tmp_path / "repo_blank_ctx"
    repo1.mkdir()
    _init_repo(repo1)
    (repo1 / "f.py").write_text("a = 1\n\n")
    _git(repo1, "add", ".")
    _git(repo1, "commit", "-qm", "base")
    (repo1 / "f.py").write_text("a = 2\n\n")
    diff1 = _git(repo1, "diff").stdout
    _git(repo1, "checkout", "-q", "--", ".")

    p1 = tmp_path / "blank_ctx.diff"
    p1.write_text(diff1[:-1])
    assert (
        subprocess.run(["git", "apply", str(p1)], cwd=repo1, check=False).returncode
        != 0
    )

    p1.write_text(ensure_patch_trailing_newline(diff1[:-1]))
    assert (
        subprocess.run(["git", "apply", str(p1)], cwd=repo1, check=False).returncode
        == 0
    )
    assert (repo1 / "f.py").read_text() == "a = 2\n\n"

    # 2. Patch ending with "\ No newline at end of file" missing its final LF:
    # normalizing the patch line ending must apply cleanly without adding a
    # trailing newline to the target file itself.
    repo2 = tmp_path / "repo_no_eof_nl"
    repo2.mkdir()
    _init_repo(repo2)
    (repo2 / "g.py").write_bytes(b"x = 1")
    _git(repo2, "add", ".")
    _git(repo2, "commit", "-qm", "base")
    (repo2 / "g.py").write_bytes(b"x = 2")
    diff2 = _git(repo2, "diff").stdout
    _git(repo2, "checkout", "-q", "--", ".")
    assert "\\ No newline at end of file" in diff2

    p2 = tmp_path / "no_eof_nl.diff"
    p2.write_text(ensure_patch_trailing_newline(diff2[:-1]))
    assert (
        subprocess.run(["git", "apply", str(p2)], cwd=repo2, check=False).returncode
        == 0
    )
    # Target file must still have no trailing newline.
    assert (repo2 / "g.py").read_bytes() == b"x = 2"


def test_run_instance_writes_patch_with_trailing_newline(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(
        "swebench.harness.run_evaluation.RUN_EVALUATION_LOG_DIR", tmp_path
    )

    container = MagicMock()
    container.id = "fake-container"
    container.exec_run.return_value = SimpleNamespace(exit_code=0, output=b"")

    captured_patch: list[str] = []

    def fake_copy_to_container(_container, src: Path, dst) -> None:
        if src.name == "patch.diff":
            captured_patch.append(src.read_text())

    test_spec = MagicMock()
    test_spec.instance_id = "repo__pkg-1"
    test_spec.eval_script = "#!/bin/bash\necho ok\n"
    test_spec.image_assets = {}

    raw_patch_no_lf = (
        "diff --git a/x.py b/x.py\n--- a/x.py\n+++ b/x.py\n@@ -1 +1 @@\n-a\n+b"
    )
    pred = {
        "instance_id": "repo__pkg-1",
        "model_name_or_path": "test-model",
        "model_patch": raw_patch_no_lf,
    }

    with (
        patch(
            "swebench.harness.run_evaluation.create_container", return_value=container
        ),
        patch(
            "swebench.harness.run_evaluation.copy_to_container",
            side_effect=fake_copy_to_container,
        ),
        patch(
            "swebench.harness.run_evaluation.exec_run_with_timeout",
            return_value=("ok", False, 0.1),
        ),
        patch(
            "swebench.harness.run_evaluation.get_eval_report",
            return_value={"repo__pkg-1": {"resolved": True}},
        ),
        patch("swebench.harness.run_evaluation.cleanup_container"),
    ):
        run_instance(
            test_spec=test_spec,
            pred=pred,
            client=MagicMock(),
            run_id="run1",
        )

    assert len(captured_patch) == 1
    assert captured_patch[0] == raw_patch_no_lf + "\n"
