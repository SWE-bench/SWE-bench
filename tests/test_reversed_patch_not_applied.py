import logging
import shlex
import shutil
import subprocess
from types import SimpleNamespace

import pytest

from swebench.harness.constants import CONTAINER_PATCH_FILE
from swebench.harness.run_evaluation import (
    _apply_model_patch,
    _meaningful_worktree_status,
)

pytestmark = pytest.mark.skipif(
    not (shutil.which("git") and shutil.which("patch")),
    reason="needs git and patch",
)

LOGGER = logging.getLogger(__name__)


class LocalContainer:
    """Runs the harness exec_run commands in a local repo."""

    def __init__(self, repo, tmp):
        self.repo = repo
        self.patch = str(tmp / "patch.diff")

    def exec_run(self, cmd, workdir=None, user=None):
        argv = shlex.split(cmd) if isinstance(cmd, str) else list(cmd)
        argv = [part.replace(CONTAINER_PATCH_FILE, self.patch) for part in argv]
        proc = subprocess.run(argv, cwd=self.repo, capture_output=True)
        return SimpleNamespace(
            exit_code=proc.returncode, output=proc.stdout + proc.stderr
        )


def git(repo, *args):
    return subprocess.run(["git", *args], cwd=repo, check=True, capture_output=True)


def new_repo(tmp_path):
    repo = tmp_path / "repo"
    repo.mkdir()
    git(repo, "init", "-q")
    git(repo, "config", "user.email", "test@example.com")
    git(repo, "config", "user.name", "test")
    (repo / "file.txt").write_text("base\n")
    git(repo, "add", "file.txt")
    git(repo, "commit", "-qm", "base")
    return repo


def test_reject_artifacts_do_not_count_as_edits():
    before = ""
    after = "?? file.txt.rej\n?? file.txt.orig\n"
    assert _meaningful_worktree_status(before) == _meaningful_worktree_status(after)
    assert (
        _meaningful_worktree_status(" M file.txt\n?? file.txt.rej\n") == " M file.txt"
    )
    noisy = "warning: LF will be replaced by CRLF\n?? file.txt.rej\n"
    assert _meaningful_worktree_status(noisy) == ""
    assert _meaningful_worktree_status(" M keep.orig\n") == " M keep.orig"


def test_reversed_patch_without_preimage_is_not_applied(tmp_path):
    repo = new_repo(tmp_path)
    (repo / "file.txt").write_text("changed\n")
    (tmp_path / "patch.diff").write_bytes(git(repo, "diff", "-R").stdout)
    git(repo, "checkout", "-q", "--", "file.txt")

    applied, _ = _apply_model_patch(LocalContainer(repo, tmp_path), LOGGER)

    assert applied is False
    assert (repo / "file.txt").read_text() == "base\n"


def test_reversed_patch_three_way_exit_zero_is_not_applied(tmp_path):
    # The pre-image blob is still in the repo, so `git apply --3way` exits 0
    # and says the patch applied, without changing the base file.
    repo = new_repo(tmp_path)
    (repo / "file.txt").write_text("changed\n")
    git(repo, "commit", "-qam", "changed")
    (tmp_path / "patch.diff").write_bytes(
        git(repo, "diff", "-R", "HEAD~1", "HEAD").stdout
    )
    git(repo, "checkout", "-q", "HEAD~1")

    applied, _ = _apply_model_patch(LocalContainer(repo, tmp_path), LOGGER)

    assert applied is False
    assert (repo / "file.txt").read_text() == "base\n"


def test_forward_patch_is_applied(tmp_path):
    repo = new_repo(tmp_path)
    (repo / "file.txt").write_text("changed\n")
    (tmp_path / "patch.diff").write_bytes(git(repo, "diff").stdout)
    git(repo, "checkout", "-q", "--", "file.txt")

    applied, _ = _apply_model_patch(LocalContainer(repo, tmp_path), LOGGER)

    assert applied is True
    assert (repo / "file.txt").read_text() == "changed\n"


def test_new_file_patch_is_applied(tmp_path):
    repo = new_repo(tmp_path)
    (repo / "added.txt").write_text("new\n")
    git(repo, "add", "added.txt")
    (tmp_path / "patch.diff").write_bytes(git(repo, "diff", "--cached").stdout)
    git(repo, "reset", "-q", "HEAD")
    (repo / "added.txt").unlink()

    applied, _ = _apply_model_patch(LocalContainer(repo, tmp_path), LOGGER)

    assert applied is True
    assert (repo / "added.txt").read_text() == "new\n"


def test_tracked_orig_file_patch_is_applied(tmp_path):
    repo = new_repo(tmp_path)
    (repo / "keep.orig").write_text("base\n")
    git(repo, "add", "keep.orig")
    git(repo, "commit", "-qm", "orig")
    (repo / "keep.orig").write_text("changed\n")
    (tmp_path / "patch.diff").write_bytes(git(repo, "diff").stdout)
    git(repo, "checkout", "-q", "--", "keep.orig")

    applied, _ = _apply_model_patch(LocalContainer(repo, tmp_path), LOGGER)

    assert applied is True
    assert (repo / "keep.orig").read_text() == "changed\n"


def test_deletion_patch_is_applied(tmp_path):
    repo = new_repo(tmp_path)
    (repo / "file.txt").unlink()
    (tmp_path / "patch.diff").write_bytes(git(repo, "diff").stdout)
    git(repo, "checkout", "-q", "--", "file.txt")

    applied, _ = _apply_model_patch(LocalContainer(repo, tmp_path), LOGGER)

    assert applied is True
    assert not (repo / "file.txt").exists()


class _ScriptedContainer:
    def __init__(self, status_after_last):
        self.status_after_last = status_after_last
        self.status = ""
        self.commands = []

    def exec_run(self, cmd, workdir=None, user=None):
        text = cmd if isinstance(cmd, str) else " ".join(cmd)
        self.commands.append(text)
        if "status --porcelain" in text:
            return SimpleNamespace(exit_code=0, output=self.status.encode())
        if "checkout" in text:
            self.status = ""
            return SimpleNamespace(exit_code=0, output=b"")
        if "git apply --check --reverse" in text:
            return SimpleNamespace(exit_code=0, output=b"")
        if text.startswith("patch "):
            self.status = self.status_after_last
            return SimpleNamespace(exit_code=1, output=b"patch failed")
        return SimpleNamespace(exit_code=1, output=b"apply failed")


def test_nonzero_command_still_counts_when_the_tree_changed():
    container = _ScriptedContainer(" M file.txt\n")

    applied, _ = _apply_model_patch(container, LOGGER)

    assert applied is True


def test_reverse_check_rejects_an_unchanged_tree():
    container = _ScriptedContainer("?? file.txt.rej\n")

    applied, output = _apply_model_patch(container, LOGGER)

    assert applied is False
    assert output == "patch failed"
