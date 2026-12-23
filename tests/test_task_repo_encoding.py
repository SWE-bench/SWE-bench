"""Task files are UTF-8 even when the command runs in a legacy locale."""

import json
import os
from pathlib import Path
import subprocess
import sys

import pytest
import yaml

from swebench.task.repo import AS_FILE


@pytest.fixture
def unicode_repo(tmp_path):
    dataset = "example/tasks"
    config = {"datasets": [dataset], "splits": ["test"], "note": "说明"}
    (tmp_path / "sweb.yaml").write_text(
        yaml.safe_dump(config, allow_unicode=True), encoding="utf-8"
    )
    task = tmp_path / "tasks" / "a__a-1"
    task.mkdir(parents=True)
    meta = {
        "instance_id": "a__a-1",
        "repo": "a/a",
        "version": "1.0",
        "base_commit": "a" * 40,
        "split": "dev",
        "image": "wrong-image",
        "log_parser": "pytest",
        "eval_type": "pass_and_fail",
        "datasets": [dataset],
        "note": "说明",
    }
    (task / "task.yaml").write_text(
        yaml.safe_dump(meta, allow_unicode=True), encoding="utf-8"
    )
    for column, filename in AS_FILE.items():
        if column in {"patch", "test_patch"}:
            data = "diff --git a/x b/x\r\n+说明\r\n"
        elif column == "eval_script":
            data = (
                "# 说明\necho '>>>>> Start Test Output'\necho '>>>>> End Test Output'\n"
            )
        else:
            data = "说明\n"
        (task / filename).write_bytes(data.encode("utf-8"))
    (task / "hints.md").write_text("提示\n", encoding="utf-8")
    (task / "tests.json").write_text(
        json.dumps({"FAIL_TO_PASS": ["测试"], "PASS_TO_PASS": []}, ensure_ascii=False),
        encoding="utf-8",
    )
    (task / "Dockerfile").write_text("FROM scratch\n# 说明\n", encoding="utf-8")
    (tmp_path / "eval").mkdir()
    (tmp_path / "eval/tasks.yaml").write_text("name: 说明\n", encoding="utf-8")
    return tmp_path


# Keep the command source ASCII so a legacy interpreter can decode its argv too.
PROBE = r"""
import locale
from pathlib import Path
import sys
from swebench.task.repo import load_config, load_task, load_dockerfiles
from swebench.task.checks import check_task_repo, errors, expected_image

root = Path(sys.argv[1])
mode = sys.argv[2]
if sys.argv[3] == "legacy":
    assert locale.getpreferredencoding(False).lower().replace("-", "") != "utf8"
if mode == "config":
    assert load_config(root)["note"] == "\u8bf4\u660e"
elif mode == "task":
    task = load_task(root / "tasks/a__a-1")
    assert task["note"] == "\u8bf4\u660e"
    assert task["patch"] == "diff --git a/x b/x\r\n+\u8bf4\u660e\r\n"
    assert task["hints_text"] == "\u63d0\u793a\n"
    assert task["FAIL_TO_PASS"] == ["\u6d4b\u8bd5"]
elif mode == "dockerfiles":
    assert load_dockerfiles(root)["a__a-1"] == "FROM scratch\n# \u8bf4\u660e\n"
elif mode == "fix":
    assert errors(check_task_repo(root, fix=True)) == []
    assert load_config(root)["splits"] == ["dev"]
    task = load_task(root / "tasks/a__a-1")
    assert task["image"] == expected_image("a__a-1")
    assert task["note"] == "\u8bf4\u660e"
elif mode == "publish":
    from swebench.task.publish import write_parquets
    assert errors(check_task_repo(root, fix=True)) == []
    out = root / "output"
    write_parquets(root, out)
    assert (out / "tasks/eval.yaml").read_text(encoding="utf-8") == "name: \u8bf4\u660e\n"
print("ok")
"""


def run_probe(root, mode, utf8):
    env = {
        **os.environ,
        "LC_ALL": "C",
        "PYTHONCOERCECLOCALE": "0",
        "PYTHONUTF8": str(utf8),
    }
    result = subprocess.run(
        [
            sys.executable,
            "-B",
            "-X",
            f"utf8={utf8}",
            "-c",
            PROBE,
            str(root),
            mode,
            "utf8" if utf8 else "legacy",
        ],
        cwd=Path(__file__).resolve().parents[1],
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=10,
    )
    assert result.returncode == 0, result.stderr
    assert result.stdout == "ok\n"


@pytest.mark.parametrize("mode", ["config", "task", "dockerfiles", "fix", "publish"])
def test_utf8_task_artifacts_work_in_a_legacy_locale(unicode_repo, mode):
    run_probe(unicode_repo, mode, utf8=0)


def test_utf8_mode_continues_to_preserve_patch_bytes(unicode_repo):
    run_probe(unicode_repo, "task", utf8=1)
