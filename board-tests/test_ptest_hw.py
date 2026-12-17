"""ptest-runner on a flashed core-image-ptest-<package> image, e.g. built with
different RISC-V tunes and compared by the ptest-tune-hw-bench workflow.

uv run pytest --lg-env boards/k3-pico-itx-8gb/client-mainline.yaml board-tests/test_ptest_hw.py

Unlike labgrid_boardkit.ptest, this runs ptest-runner over ssh, as oe-core's
ptest testimage case does: at 115200 baud, a chatty ptest would spend its time
waiting for the serial console. Its output goes to ``PTEST_LOG`` (default
ptest.log). ``PTEST_TIMEOUT`` and ``PTEST_RUNNER_TIMEOUT`` are as in
labgrid_boardkit.ptest; ``TUNE``, if set, is the DEFAULTTUNE the running image
must have been built with.
"""

import os
import subprocess
import time
from pathlib import Path

import pytest

# The image allows root login with an empty password; its host key is new on
# every flash.
SSH = [
    "ssh",
    "-oBatchMode=yes",
    "-oUserKnownHostsFile=/dev/null",
    "-oStrictHostKeyChecking=no",
    "-oLogLevel=ERROR",
    "-oConnectTimeout=10",
    "-oServerAliveInterval=30",
]


@pytest.fixture(scope="module")
def ssh(shell):
    """ssh command line for the booted board, once it answers."""
    addrs = []
    for _ in range(30):
        out = shell.run("ip -4 -o addr show scope global")[0]
        addrs = [line.split()[3].split("/")[0] for line in out if " inet " in line]
        if addrs and subprocess.run([*SSH, f"root@{addrs[0]}", "true"]).returncode == 0:
            return [*SSH, f"root@{addrs[0]}"]
        time.sleep(5)
    pytest.fail(f"can't ssh to the board (addresses: {addrs})")


def test_booted_tune(shell):
    """The board runs the image just flashed, not an earlier tune's."""
    info = shell.run_check("cat /etc/buildinfo")
    if tune := os.environ.get("TUNE"):
        assert f"DEFAULTTUNE = {tune}" in [line.strip() for line in info]
    # Kernel messages (e.g. for crashing tests) are written to the serial
    # console synchronously; keep them in dmesg only.
    shell.run_check("dmesg -n 1")


def test_ssh(ssh):
    """Waits for ssh here, so that test_ptests only times ptest-runner."""


def test_ptests(ssh):
    cmd = "ptest-runner"
    # ptest-runner kills a ptest silent for this long (its default: 300s)
    if runner_timeout := os.environ.get("PTEST_RUNNER_TIMEOUT"):
        cmd += f" -t {int(runner_timeout)}"
    log = Path(os.environ.get("PTEST_LOG", "ptest.log"))
    with log.open("wb") as f:
        rc = subprocess.run(
            [*ssh, cmd],
            stdin=subprocess.DEVNULL,
            stdout=f,
            stderr=subprocess.STDOUT,
            timeout=int(os.environ.get("PTEST_TIMEOUT", 1200)),
        ).returncode
    assert "STOP: ptest-runner" in log.read_text(errors="replace"), "ptest-runner didn't finish"
    assert rc == 0
