import json
import re
import shlex
import traceback

from argparse import ArgumentTypeError
from concurrent.futures import ThreadPoolExecutor, as_completed
from datasets import Dataset, load_dataset, load_from_disk
from dotenv import load_dotenv
from pathlib import Path
from tqdm import tqdm
from typing import cast
from swebench.harness.constants import (
    END_TEST_OUTPUT,
    SPEC_PASSED_PREFIX,
    SPEC_RESULTS_RECORDED,
    START_TEST_OUTPUT,
    TEST_EXIT_CODE,
    TEST_EXIT_CODE_VAR,
)
from swebench.types import SWEbenchInstance, TestSpec


load_dotenv()


class EvaluationError(Exception):
    def __init__(self, instance_id, message, logger):
        super().__init__(message)
        self.super_str = super().__str__()
        self.instance_id = instance_id
        self.log_path = logger.log_file
        self.logger = logger

    def __str__(self):
        return (
            f"Error in evaluation for {self.instance_id}: {self.super_str}\n"
            f"Check ({self.log_path}) for more information."
        )


def get_predictions_from_file(
    predictions_path: str,
    dataset_name: str,
    split: str,
    task_repo: str | None = None,
    instance_ids: list | None = None,
):
    if predictions_path == "gold":
        print("Using gold predictions - ignoring predictions_path")
        # the gold patch has to come from wherever the rest of the instance came from,
        # or a run against a task repo silently grades the dataset's patch instead and
        # never notices the two disagreeing
        if task_repo:
            from swebench.task.repo import load_task_repo

            dataset = load_task_repo(task_repo, instance_ids)
            if not instance_ids:
                dataset = [d for d in dataset if d.get("split") == split]
        else:
            dataset = load_swebench_dataset(dataset_name, split, instance_ids)
        return [
            {
                "instance_id": datum["instance_id"],
                "model_patch": datum["patch"],
                "model_name_or_path": "gold",
            }
            for datum in dataset
        ]
    if predictions_path.endswith(".json"):
        with open(predictions_path, "r") as f:
            predictions = json.load(f)
            if isinstance(predictions, dict):
                predictions = list(
                    predictions.values()
                )  # compatible with SWE-agent predictions
            if not isinstance(predictions, list):
                raise ValueError(
                    "Predictions must be a list[prediction] or a dictionary[instance_id: prediction]"
                )
    elif predictions_path.endswith(".jsonl"):
        with open(predictions_path, "r") as f:
            predictions = [json.loads(line) for line in f]
    else:
        raise ValueError("Predictions path must be .json or .jsonl")

    # Validate that each prediction has an instance_id
    for pred in predictions:
        if not isinstance(pred, dict):
            raise ValueError(f"Each prediction must be a dictionary, got {type(pred)}")
        if "instance_id" not in pred:
            raise ValueError(f"Each prediction must contain '{'instance_id'}'")

    return predictions


def run_threadpool(func, payloads, max_workers):
    if max_workers <= 0:
        return run_sequential(func, payloads)
    succeeded, failed = [], []
    with tqdm(total=len(payloads), smoothing=0) as pbar:
        with ThreadPoolExecutor(max_workers=max_workers) as executor:
            # Create a future for running each instance
            futures = {executor.submit(func, *payload): payload for payload in payloads}
            # Wait for each future to complete
            for future in as_completed(futures):
                try:
                    # Check if instance ran successfully
                    future.result()
                    succeeded.append(futures[future])
                except Exception as e:
                    print(f"{type(e)}: {e}")
                    traceback.print_exc()
                    failed.append(futures[future])
                # Update progress bar
                pbar.update(1)
                pbar.set_description(
                    f"{len(succeeded)} ran successfully, {len(failed)} failed"
                )
    return succeeded, failed


def run_sequential(func, args_list):
    """
    Run a function with a list of arguments sequentially
    """
    succeeded, failed = [], []
    pbar = tqdm(total=len(args_list), smoothing=0)
    for args in args_list:
        try:
            func(*args)
            succeeded.append(args)
        except Exception:
            traceback.print_exc()
            failed.append(args)
        pbar.update(1)
        pbar.set_description(f"{len(succeeded)} ran successfully, {len(failed)} failed")
    pbar.close()
    return succeeded, failed


def load_swebench_dataset(
    name="SWE-bench/SWE-bench", split="test", instance_ids=None
) -> list[SWEbenchInstance]:
    """
    Load SWE-bench dataset from Hugging Face Datasets or local .json/.jsonl file
    """
    # check that all instance IDs are in the dataset
    if instance_ids:
        instance_ids = set(instance_ids)
    # Load from local file
    if name.endswith(".json"):
        dataset = json.loads(Path(name).read_text())
    elif name.endswith(".jsonl"):
        dataset = [json.loads(line) for line in Path(name).read_text().splitlines()]
    elif name.endswith(".parquet"):
        dataset = cast(Dataset, load_dataset("parquet", data_files=name, split="train"))
    else:
        # Load from Hugging Face Datasets
        if name.lower() in {"swe-bench", "swebench", "swe_bench"}:
            name = "SWE-bench/SWE-bench"
        elif name.lower() in {
            "swe-bench-lite",
            "swebench-lite",
            "swe_bench_lite",
            "swe-bench_lite",
            "lite",
        }:
            name = "SWE-bench/SWE-bench_Lite"
        parquet_path = Path(name) / f"{split}.parquet"
        if parquet_path.exists():
            dataset = cast(
                Dataset,
                load_dataset("parquet", data_files=str(parquet_path), split="train"),
            )
        elif (Path(name) / split / "dataset_info.json").exists():
            dataset = cast(Dataset, load_from_disk(Path(name) / split))
        else:
            dataset = cast(Dataset, load_dataset(name, split=split))
    dataset_ids = {instance["instance_id"] for instance in dataset}
    if instance_ids:
        if instance_ids - dataset_ids:
            raise ValueError(
                (
                    "Some instance IDs not found in dataset!"
                    f"\nMissing IDs:\n{' '.join(instance_ids - dataset_ids)}"
                )
            )
        dataset = [
            instance for instance in dataset if instance["instance_id"] in instance_ids
        ]
    return [cast(SWEbenchInstance, instance) for instance in dataset]


def str2bool(v):
    """
    Minor helper function to convert string to boolean
    """
    if isinstance(v, bool):
        return v
    if v.lower() in ("yes", "true", "t", "y", "1"):
        return True
    elif v.lower() in ("no", "false", "f", "n", "0"):
        return False
    else:
        raise ArgumentTypeError("Boolean value expected.")


def optional_str(value: str) -> str | None:
    """
    Convert special string values to None, otherwise return the string as-is.
    """
    if value.lower() in ("none", "null", ""):
        return None
    return value


def parse_eval_script(eval_script: str) -> list[str]:
    """Parse an eval.sh script into a command list (strip shebang + set flags)."""
    return [
        line
        for line in eval_script.strip().split("\n")
        if line not in ("#!/bin/bash", "set -uxo pipefail")
    ]


_JASMINE_BIN_RE = re.compile(
    r"(?:\bnode\s+)?(?P<bin>(?:\./)?node_modules/\.bin/jasmine)\b"
)
_JASMINE_CONFIG_RE = re.compile(
    r"--config(?:=|\s+)(?:\"([^\"]+)\"|'([^']+)'|([^\s'\";&|]+))"
)
_JASMINE_DEFAULT_CONFIG = "spec/support/jasmine.json"
_JASMINE_REPORTER_PATH = "/tmp/swebench_jasmine_reporter.cjs"
_GIT_CHECKOUT_SHA_RE = re.compile(r"^\s*git\s+checkout\s+([0-9a-f]{7,40})\b")


def _jasmine_reporter_setup_lines() -> list[str]:
    """Shell commands that write a CJS preload reporter for Jasmine CLI runs.

    Works on both CommonJS and ``"type": "module"`` packages across Jasmine 3.x
    and 4.x+ without modifying any tracked repository file or requiring extra
    npm packages.

    In Jasmine 3.1/3.2, ``Jasmine.prototype.execute`` registers
    ``this.completionReporter`` (whose ``jasmineDone`` calls ``process.exit``
    synchronously) before calling ``this.env.execute()``. Wrapping
    ``addReporter`` injects our reporter immediately before
    ``completionReporter`` so ``jasmineDone`` flushes ``SPEC_RESULTS_RECORDED``
    before exit, while keeping the ``env.execute`` fallback for Jasmine 4.x+.
    """
    return [
        f"cat <<'EOF_SWEBENCH_JASMINE_REPORTER' > {_JASMINE_REPORTER_PATH}",
        "const fs = require('fs');",
        "const jasminePath = require.resolve('jasmine', { paths: [process.cwd()] });",
        "const Jasmine = require(jasminePath);",
        "const writeLine = function (line) {",
        "  try {",
        "    fs.writeSync(1, line);",
        "  } catch (_err) {",
        "    process.stdout.write(line);",
        "  }",
        "};",
        "const swebenchReporter = {",
        "  specDone: function (result) {",
        "    if (result && result.status === 'passed' && result.fullName) {",
        "      const name = String(result.fullName).replace(/[\\r\\n]+/g, ' ');",
        f"      writeLine('\\n{SPEC_PASSED_PREFIX} ' + name + '\\n');",
        "    }",
        "  },",
        "  jasmineDone: function () {",
        f"    writeLine('\\n{SPEC_RESULTS_RECORDED}\\n');",
        "  },",
        "};",
        "const registeredEnvs = new WeakSet();",
        "const wrappedEnvs = new WeakSet();",
        "const origAddReporter = Jasmine.prototype.addReporter;",
        "if (typeof origAddReporter === 'function') {",
        "  Jasmine.prototype.addReporter = function (reporter) {",
        "    if (",
        "      reporter &&",
        "      reporter === this.completionReporter &&",
        "      this.env &&",
        "      !registeredEnvs.has(this.env)",
        "    ) {",
        "      registeredEnvs.add(this.env);",
        "      origAddReporter.call(this, swebenchReporter);",
        "    }",
        "    return origAddReporter.apply(this, arguments);",
        "  };",
        "}",
        "const origClearReporters = Jasmine.prototype.clearReporters;",
        "if (typeof origClearReporters === 'function') {",
        "  Jasmine.prototype.clearReporters = function () {",
        "    if (this.env) {",
        "      registeredEnvs.delete(this.env);",
        "    }",
        "    return origClearReporters.apply(this, arguments);",
        "  };",
        "}",
        "const origExecute = Jasmine.prototype.execute;",
        "Jasmine.prototype.execute = function () {",
        "  const self = this;",
        "  const env = this.env;",
        "  if (env && !wrappedEnvs.has(env)) {",
        "    wrappedEnvs.add(env);",
        "    const origEnvAddReporter = env.addReporter;",
        "    if (typeof origEnvAddReporter === 'function') {",
        "      env.addReporter = function (reporter) {",
        "        if (",
        "          reporter &&",
        "          reporter === self.completionReporter &&",
        "          !registeredEnvs.has(env)",
        "        ) {",
        "          registeredEnvs.add(env);",
        "          origEnvAddReporter.call(env, swebenchReporter);",
        "        }",
        "        return origEnvAddReporter.apply(this, arguments);",
        "      };",
        "    }",
        "    const origEnvClearReporters = env.clearReporters;",
        "    if (typeof origEnvClearReporters === 'function') {",
        "      env.clearReporters = function () {",
        "        registeredEnvs.delete(env);",
        "        return origEnvClearReporters.apply(this, arguments);",
        "      };",
        "    }",
        "    const origEnvExecute = env.execute;",
        "    env.execute = function () {",
        "      if (!registeredEnvs.has(env)) {",
        "        registeredEnvs.add(env);",
        "        origEnvAddReporter.call(env, swebenchReporter);",
        "      }",
        "      return origEnvExecute.apply(this, arguments);",
        "    };",
        "  }",
        "  return origExecute.apply(this, arguments);",
        "};",
        "EOF_SWEBENCH_JASMINE_REPORTER",
    ]


def instrument_jasmine_eval_script(eval_script_list: list[str]) -> list[str]:
    """Harden Jasmine eval scripts against skipped FAIL_TO_PASS tests (#770).

    1. Restores the Jasmine config file (``--config=<path>``, defaulting to
       ``spec/support/jasmine.json``) from the base commit (or removes it if
       untracked at base) before ``test_patch`` is applied so a submitted model
       patch cannot narrow ``spec_files`` to exclude ``FAIL_TO_PASS`` tests
       while still letting ``test_patch`` override it.
    2. Preloads a minimal Jasmine reporter that logs each passing spec's full
       name so grading can require positive pass evidence for ``FAIL_TO_PASS``.

    Non-Jasmine eval scripts are returned untouched.
    """
    if any(_JASMINE_REPORTER_PATH in line for line in eval_script_list):
        return eval_script_list

    start_idx = next(
        (i for i, line in enumerate(eval_script_list) if START_TEST_OUTPUT in line),
        None,
    )
    end_idx = next(
        (i for i, line in enumerate(eval_script_list) if END_TEST_OUTPUT in line),
        None,
    )
    if start_idx is None or end_idx is None or end_idx <= start_idx:
        return eval_script_list

    jasmine_indices: list[int] = []
    config_paths: list[str] = []
    for idx in range(start_idx + 1, end_idx):
        line = eval_script_list[idx]
        if _JASMINE_BIN_RE.search(line):
            jasmine_indices.append(idx)
            cfg_match = _JASMINE_CONFIG_RE.search(line)
            cfg_path = (
                next((g for g in cfg_match.groups() if g), _JASMINE_DEFAULT_CONFIG)
                if cfg_match
                else _JASMINE_DEFAULT_CONFIG
            )
            if cfg_path not in config_paths:
                config_paths.append(cfg_path)

    if not jasmine_indices:
        return eval_script_list

    base_ref = "HEAD"
    for line in eval_script_list[:start_idx]:
        sha_match = _GIT_CHECKOUT_SHA_RE.match(line)
        if sha_match:
            base_ref = sha_match.group(1)
            break

    updated = list(eval_script_list)
    for idx in jasmine_indices:
        if _JASMINE_REPORTER_PATH not in updated[idx]:
            updated[idx] = _JASMINE_BIN_RE.sub(
                rf"node -r {_JASMINE_REPORTER_PATH} \g<bin>",
                updated[idx],
            )

    # Write the preload reporter immediately before the test-output start marker.
    reporter_lines = _jasmine_reporter_setup_lines()
    updated[start_idx:start_idx] = reporter_lines

    # Restore Jasmine config files from base (or remove if created by the model
    # patch) before test_patch is applied.
    restore_cmds = [
        (
            f"git checkout {base_ref} -- {shlex.quote(cfg)} 2>/dev/null"
            f" || rm -f {shlex.quote(cfg)}"
        )
        for cfg in config_paths
    ]
    apply_idx = next(
        (i for i in range(start_idx) if updated[i].lstrip().startswith("git apply ")),
        start_idx,
    )
    updated[apply_idx:apply_idx] = restore_cmds
    return updated


def record_test_exit_code(eval_script_list: list[str]) -> list[str]:
    """Make the eval script record the test command's own exit status.

    Eval scripts end with a `git checkout` that resets the test files, and run
    under `set -uxo pipefail` without `-e`, so the script's exit status is the
    reset's, not the tests'. Capturing `$?` immediately after the test command
    and echoing it after the end marker keeps the value out of the parsed region.
    """
    for i, line in enumerate(eval_script_list):
        if END_TEST_OUTPUT in line:
            return [
                *eval_script_list[:i],
                f"{TEST_EXIT_CODE_VAR}=$?",
                line,
                f'echo "{TEST_EXIT_CODE}: ${TEST_EXIT_CODE_VAR}"',
                *eval_script_list[i + 1 :],
            ]
    # No end marker (unrecognized script shape): leave it untouched, and grading
    # falls back to the pre-existing behavior of trusting the log alone.
    return eval_script_list


def _parse_image_assets(raw) -> dict:
    """image_assets ships as a JSON string in the HF datasets, dict when local."""
    if not raw:
        return {}
    return json.loads(raw) if isinstance(raw, str) else raw


def make_test_spec(instance: dict) -> TestSpec:
    """
    Build a TestSpec from a dataset instance.

    The instance dict must contain: instance_id, image, repo, version,
    FAIL_TO_PASS, PASS_TO_PASS, log_parser, eval_type, eval_script.
    """
    f2p = instance["FAIL_TO_PASS"]
    p2p = instance["PASS_TO_PASS"]
    return TestSpec(
        instance_id=instance["instance_id"],
        image=instance["image"],
        eval_script_list=record_test_exit_code(
            instrument_jasmine_eval_script(parse_eval_script(instance["eval_script"]))
        ),
        repo=instance["repo"],
        version=instance["version"],
        FAIL_TO_PASS=json.loads(f2p) if isinstance(f2p, str) else f2p,
        PASS_TO_PASS=json.loads(p2p) if isinstance(p2p, str) else p2p,
        log_parser=instance["log_parser"],
        eval_type=instance["eval_type"],
        image_assets=_parse_image_assets(instance.get("image_assets")),
    )
