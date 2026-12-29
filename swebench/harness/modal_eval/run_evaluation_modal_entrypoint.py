# Sandbox entrypoint script for running evals on Modal.
#
# In a perfect world, we would execute commands using the Sandbox directly, but Modal imposes
# a container stdio rate limit of 64 KiB/s. Some test harnesses exceed this limit which leads
# to "dropped container output" logs that interfere with parsing the test output. Instead,
# we mount and run this script in the Sandbox to control the rate at which stdio is streamed to
# the container.
import asyncio
import codecs
import sys
import argparse

# 64 KiB // 2 to be safe
STDIO_RATE_LIMIT_BYTES_PER_SEC = 64 * 1024 // 2


async def exec(command: str) -> int:
    p = await asyncio.create_subprocess_shell(
        command,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
        limit=1024 * 1024,
    )

    async def read_stream(stream, output):
        tokens = STDIO_RATE_LIMIT_BYTES_PER_SEC
        last_refill = asyncio.get_event_loop().time()
        buffer = bytearray()

        # readline() discards an over-limit line before raising ValueError.
        while remaining_data := await stream.read(8192):
            while remaining_data:
                current_time = asyncio.get_event_loop().time()
                time_passed = current_time - last_refill

                tokens = min(
                    STDIO_RATE_LIMIT_BYTES_PER_SEC,
                    tokens + (time_passed * STDIO_RATE_LIMIT_BYTES_PER_SEC),
                )
                last_refill = current_time

                chunk_size = min(
                    len(remaining_data), STDIO_RATE_LIMIT_BYTES_PER_SEC, int(tokens)
                )

                if chunk_size == 0:
                    sleep_time = max(
                        0.01,
                        (0.01 * STDIO_RATE_LIMIT_BYTES_PER_SEC - tokens)
                        / STDIO_RATE_LIMIT_BYTES_PER_SEC,
                    )
                    await asyncio.sleep(sleep_time)
                    continue

                buffer.extend(remaining_data[:chunk_size])
                remaining_data = remaining_data[chunk_size:]
                tokens -= chunk_size

                # Carry incomplete UTF-8 characters across reads and rate-limited
                # writes. Pass other bytes through unchanged, even if invalid.
                _, consumed = codecs.utf_8_decode(buffer, "surrogateescape")
                if consumed:
                    output.write(buffer[:consumed])
                    output.flush()
                    del buffer[:consumed]

        if buffer:
            output.write(buffer)
            output.flush()

    await asyncio.gather(
        read_stream(p.stdout, sys.stdout.buffer),
        read_stream(p.stderr, sys.stderr.buffer),
    )

    return await p.wait()


async def main(command: str):
    returncode = await exec(command)
    exit(returncode)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Execute a shell command and stream output"
    )
    parser.add_argument("command", type=str, help="The shell command to execute")
    args = parser.parse_args()

    asyncio.run(main(args.command))
