"""Exercise the Modal sandbox entrypoint locally, without a Modal sandbox."""

import asyncio
import shlex
import sys

import pytest

from swebench.harness.modal_eval import run_evaluation_modal_entrypoint as entrypoint


@pytest.mark.parametrize("size", [1024 * 1024, 1024 * 1024 + 1])
def test_long_lines_reach_both_streams(size, monkeypatch, capsysbinary):
    # Keep the real subprocess pipes and avoid waiting for the rate limiter.
    monkeypatch.setattr(entrypoint, "STDIO_RATE_LIMIT_BYTES_PER_SEC", 2 * size)
    suffix = b"\nnext\n"
    script = (
        "import sys\n"
        f"sys.stdout.buffer.write(b'x' * {size} + {suffix!r})\n"
        f"sys.stderr.buffer.write(b'y' * {size})\n"
        "sys.exit(7)"
    )

    assert asyncio.run(entrypoint.exec(shlex.join([sys.executable, "-c", script]))) == 7
    out, err = capsysbinary.readouterr()
    assert (len(out), len(err)) == (size + len(suffix), size)
    assert out == b"x" * size + suffix
    assert err == b"y" * size


def test_utf8_across_reads_and_partial_character_at_eof(monkeypatch, capsysbinary):
    write = sys.stdout.buffer.write

    def write_utf8(data):
        data.decode("utf-8")  # Each write must be independently decodable.
        return write(data)

    monkeypatch.setattr(sys.stdout.buffer, "write", write_utf8)
    # A three-byte character straddles the first 8192-byte read.
    script = (
        "import sys\n"
        "sys.stdout.buffer.write(b'x' * 8191 + '€'.encode())\n"
        "sys.stderr.buffer.write(b'\\xe2')"
    )

    assert asyncio.run(entrypoint.exec(shlex.join([sys.executable, "-c", script]))) == 0
    out, err = capsysbinary.readouterr()
    assert out == b"x" * 8191 + "€".encode()
    assert err == b"\xe2"
